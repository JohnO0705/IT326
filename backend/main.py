import asyncio
from collections import deque
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from hashlib import sha256
import logging
import secrets
from threading import Lock
from time import monotonic
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from User import User
from backend.config import Settings
from backend.controllers import AccountController, TaskController
from backend.database import DATABASE_ERRORS, Database
from backend.email_sender import EmailSender
from backend.errors import ServiceError
from backend.repository import TaskBuddyRepository
from backend.schemas import (
    CreateSubtaskRequest, CreateTaskRequest, DeleteAccountRequest, EditAccountRequest,
    LoginRequest, PasswordConfirmationRequest, PasswordResetRequest, RegisterRequest, ReminderRequest,
    SessionResponse, SubtaskResponse, TaskResponse, UpdateSubtaskRequest, UpdateTaskRequest,
    UserResponse,
)
from backend.services import AccountService, ReminderService, TaskService

LOGGER = logging.getLogger("taskbuddy")
VERSION = "1.0.0"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    database = Database(settings)
    sender = EmailSender(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        try:
            database.open()
            if not settings.email_configured:
                yield
                return
            with database.session() as session:
                scheduler = ReminderService(TaskBuddyRepository(session), sender)
                scheduler.start_scheduler(settings.reminder_poll_seconds)
                try:
                    yield
                finally:
                    await asyncio.to_thread(scheduler.stop_scheduler)
        finally:
            database.close()

    app = FastAPI(title="TaskBuddy API", version=VERSION, lifespan=lifespan,
                  description="TaskBuddy desktop accounts, tasks, subtasks, reminders and JSON export.")
    app.state.database = database
    app.state.settings = settings
    bearer = HTTPBearer(auto_error=False)

    def get_repository() -> Iterator[TaskBuddyRepository]:
        with database.session() as session, session.begin():
            yield TaskBuddyRepository(session)

    RepositoryDep = Annotated[TaskBuddyRepository, Depends(get_repository, scope="function")]

    def account_controller(repository: RepositoryDep) -> AccountController:
        return AccountController(AccountService(repository, settings))

    AccountDep = Annotated[AccountController, Depends(account_controller)]

    def token(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> str:
        if credentials is None or credentials.scheme.lower() != "bearer":
            raise HTTPException(401, "Please log in to continue.", headers={"WWW-Authenticate": "Bearer"})
        return credentials.credentials

    TokenDep = Annotated[str, Depends(token)]

    def current_user(access_token: TokenDep, repository: RepositoryDep) -> User:
        return AccountService(repository, settings).current_user(access_token)

    UserDep = Annotated[User, Depends(current_user)]

    hidden_grants: dict[bytes, tuple[bytes, float]] = {}
    hidden_grant_lock = Lock()

    def digest(value: str) -> bytes:
        return sha256(value.encode("utf-8")).digest()

    def lock_hidden_tasks(access_token: str) -> None:
        with hidden_grant_lock:
            hidden_grants.pop(digest(access_token), None)

    def hidden_access(access_token: TokenDep, unlock_token: Annotated[
            str | None, Header(alias="X-TaskBuddy-Hidden-Token")] = None) -> bool:
        if unlock_token is None:
            return False
        with hidden_grant_lock:
            grant = hidden_grants.get(digest(access_token))
        return grant is not None and monotonic() < grant[1] and secrets.compare_digest(grant[0], digest(unlock_token))

    def task_controller(repository: RepositoryDep,
                        hidden_unlocked: Annotated[bool, Depends(hidden_access)]) -> TaskController:
        return TaskController(TaskService(repository, hidden_unlocked=hidden_unlocked),
                              ReminderService(repository, sender, hidden_unlocked=hidden_unlocked))

    TaskDep = Annotated[TaskController, Depends(task_controller)]

    attempts: dict[tuple[str, ...], deque[float]] = {}
    attempt_lock = Lock()

    def limit_auth(request: Request, action: str, username: str) -> None:
        now = monotonic()
        peer = request.client.host if request.client else "local"
        with attempt_lock:
            for key in list(attempts):
                while attempts[key] and attempts[key][0] < now - 60:
                    attempts[key].popleft()
                if not attempts[key]:
                    del attempts[key]
            keys = [("peer", peer), (action, peer, username.strip().casefold())]
            for key, limit in zip(keys, (60, 10)):
                if len(attempts.get(key, ())) >= limit:
                    raise HTTPException(429, "Too many attempts. Wait a minute and try again.",
                                        headers={"Retry-After": "60"})
            if len(attempts) > 4096:
                attempts.clear()
            for key in keys:
                attempts.setdefault(key, deque()).append(now)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, error):
        details = [{"loc": list(item["loc"]), "msg": item["msg"]} for item in error.errors()]
        return JSONResponse(status_code=422, content={"detail": details})

    @app.exception_handler(ServiceError)
    async def service_error(request, error):
        status = {"unauthorized": 401, "forbidden": 403, "not_found": 404, "conflict": 409, "invalid": 400}[error.kind]
        headers = {"WWW-Authenticate": "Bearer"} if status == 401 else None
        return JSONResponse(status_code=status, content={"detail": str(error)}, headers=headers)

    @app.exception_handler(ValueError)
    async def invalid_value(request, error):
        return JSONResponse(status_code=400, content={"detail": str(error)})

    async def database_error(request, error):
        LOGGER.error("Database operation failed", exc_info=(type(error), error, error.__traceback__))
        return JSONResponse(status_code=503, content={"detail": "The database is temporarily unavailable. Please try again."})

    for error_type in DATABASE_ERRORS:
        app.add_exception_handler(error_type, database_error)

    @app.get("/health", tags=["Status"])
    def health():
        database.ping()
        return {"status": "ok", "database": "sqlite",
                "version": VERSION, "email_reminders": settings.email_configured}

    @app.post("/auth/register", response_model=SessionResponse, status_code=201, tags=["Accounts"])
    def register(details: RegisterRequest, request: Request, controller: AccountDep):
        limit_auth(request, "register", details.username)
        return controller.register(details)

    @app.post("/auth/login", response_model=SessionResponse, tags=["Accounts"])
    def login(details: LoginRequest, request: Request, controller: AccountDep):
        limit_auth(request, "login", details.username)
        return controller.login(details)

    @app.post("/auth/logout", status_code=204, tags=["Accounts"])
    def logout(access_token: TokenDep, user: UserDep, controller: AccountDep):
        controller.logout(access_token)
        lock_hidden_tasks(access_token)
        return Response(status_code=204)

    @app.post("/auth/hidden-tasks", tags=["Accounts"])
    def unlock_hidden_tasks(details: PasswordConfirmationRequest, request: Request, response: Response,
                            user: UserDep, access_token: TokenDep, controller: AccountDep) -> dict[str, str]:
        limit_auth(request, "unlock-hidden-tasks", user.username)
        controller.verify_current_password(user, details.password)
        unlock_token = secrets.token_urlsafe(32)
        now = monotonic()
        with hidden_grant_lock:
            for key in [key for key, (_, expires) in hidden_grants.items() if expires <= now]:
                del hidden_grants[key]
            hidden_grants[digest(access_token)] = (digest(unlock_token), now + settings.session_hours * 3600)
        response.headers["Cache-Control"] = "no-store"
        return {"unlock_token": unlock_token}

    @app.delete("/auth/hidden-tasks", status_code=204, tags=["Accounts"])
    def relock_hidden_tasks(access_token: TokenDep, user: UserDep):
        lock_hidden_tasks(access_token)
        return Response(status_code=204)

    @app.get("/auth/recovery-question", tags=["Accounts"])
    def recovery_question(request: Request, controller: AccountDep,
                          username: str = Query(min_length=1, max_length=40)):
        limit_auth(request, "question", username)
        return controller.recovery_question(username)

    @app.post("/auth/reset-password", status_code=204, tags=["Accounts"])
    def reset_password(details: PasswordResetRequest, request: Request, controller: AccountDep):
        limit_auth(request, "reset", details.username)
        controller.reset_password(details)
        return Response(status_code=204)

    @app.get("/users/me", response_model=UserResponse, tags=["Accounts"])
    def me(access_token: TokenDep, controller: AccountDep):
        return controller.me(access_token)

    @app.patch("/users/me", response_model=UserResponse, tags=["Accounts"])
    def edit_account(details: EditAccountRequest, user: UserDep, access_token: TokenDep, controller: AccountDep):
        result = controller.edit_account(user, details, access_token)
        if details.new_password is not None:
            lock_hidden_tasks(access_token)
        return result

    @app.delete("/users/me", status_code=204, tags=["Accounts"])
    def delete_account(details: DeleteAccountRequest, user: UserDep, access_token: TokenDep, controller: AccountDep):
        controller.delete_account(user, details)
        lock_hidden_tasks(access_token)
        return Response(status_code=204)

    @app.get("/tasks", response_model=list[TaskResponse], tags=["Tasks"])
    def list_tasks(user: UserDep, controller: TaskDep,
                   view: Literal["active", "hidden", "deleted"] = "active",
                   search: str = Query(default="", max_length=200),
                   sort: Literal["newest", "oldest", "title_asc", "title_desc"] = "newest",
                   completion: Literal["all", "open", "completed"] = "all"):
        return controller.list_tasks(user, view, search, sort, completion)

    @app.post("/tasks", response_model=TaskResponse, status_code=201, tags=["Tasks"])
    def create_task(details: CreateTaskRequest, user: UserDep, controller: TaskDep):
        return controller.create_task(user, details)

    @app.get("/tasks/export", tags=["Tasks"])
    def export_tasks(user: UserDep, controller: TaskDep):
        return Response(
            content=controller.export_tasks(user), media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="taskbuddy-tasks.json"'},
        )

    @app.delete("/tasks/deleted", response_model=dict[str, int], tags=["Tasks"])
    def empty_deleted(user: UserDep, controller: TaskDep) -> dict[str, int]:
        return controller.empty_deleted(user)

    @app.get("/tasks/{task_id}", response_model=TaskResponse, tags=["Tasks"])
    def get_task(task_id: int, user: UserDep, controller: TaskDep):
        return controller.get_task(user, task_id)

    @app.patch("/tasks/{task_id}", response_model=TaskResponse, tags=["Tasks"])
    def update_task(task_id: int, details: UpdateTaskRequest, user: UserDep, controller: TaskDep):
        return controller.update_task(user, task_id, details)

    @app.delete("/tasks/{task_id}", status_code=204, tags=["Tasks"])
    def delete_task(task_id: int, user: UserDep, controller: TaskDep):
        controller.delete_task(user, task_id)
        return Response(status_code=204)

    @app.post("/tasks/{task_id}/restore", response_model=TaskResponse, tags=["Tasks"])
    def restore_task(task_id: int, user: UserDep, controller: TaskDep):
        return controller.restore_task(user, task_id)

    @app.get("/tasks/{task_id}/subtasks", response_model=list[SubtaskResponse], tags=["Subtasks"])
    def list_subtasks(task_id: int, user: UserDep, controller: TaskDep):
        return controller.list_subtasks(user, task_id)

    @app.post("/tasks/{task_id}/subtasks", response_model=bool, status_code=201, tags=["Subtasks"])
    def add_subtask(task_id: int, details: CreateSubtaskRequest, user: UserDep, controller: TaskDep) -> bool:
        return controller.add_subtask(user, task_id, details)

    @app.get("/subtasks/{subtask_id}", response_model=SubtaskResponse, tags=["Subtasks"])
    def get_subtask(subtask_id: int, user: UserDep, controller: TaskDep):
        return controller.get_subtask(user, subtask_id)

    @app.patch("/subtasks/{subtask_id}", response_model=bool, tags=["Subtasks"])
    def edit_subtask(subtask_id: int, details: UpdateSubtaskRequest, user: UserDep, controller: TaskDep) -> bool:
        return controller.edit_subtask(user, subtask_id, details)

    @app.delete("/subtasks/{subtask_id}", status_code=204, tags=["Subtasks"])
    def delete_subtask(subtask_id: int, user: UserDep, controller: TaskDep):
        controller.delete_subtask(user, subtask_id)
        return Response(status_code=204)

    @app.post("/tasks/{task_id}/reminder", response_model=bool, status_code=201, tags=["Reminders"])
    def set_task_reminder(task_id: int, details: ReminderRequest, user: UserDep, controller: TaskDep) -> bool:
        return controller.set_reminder(user, task_id, "task", details)

    @app.post("/subtasks/{subtask_id}/reminder", response_model=bool, status_code=201, tags=["Reminders"])
    def set_subtask_reminder(subtask_id: int, details: ReminderRequest, user: UserDep, controller: TaskDep) -> bool:
        return controller.set_reminder(user, subtask_id, "subtask", details)

    @app.patch("/reminders/{reminder_id}", response_model=bool, tags=["Reminders"])
    def edit_reminder(reminder_id: int, details: ReminderRequest, user: UserDep, controller: TaskDep) -> bool:
        return controller.edit_reminder(user, reminder_id, details)

    @app.delete("/reminders/{reminder_id}", status_code=204, tags=["Reminders"])
    def delete_reminder(reminder_id: int, user: UserDep, controller: TaskDep):
        controller.delete_reminder(user, reminder_id)
        return Response(status_code=204)

    return app
