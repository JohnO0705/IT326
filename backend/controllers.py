from User import User
from backend.public_data import subtask_data, task_data, user_data
from backend.schemas import (
    CreateSubtaskRequest, CreateTaskRequest, DeleteAccountRequest, EditAccountRequest,
    LoginRequest, PasswordResetRequest, RegisterRequest, ReminderRequest, SessionResponse,
    SubtaskResponse, TaskResponse, UpdateSubtaskRequest, UpdateTaskRequest, UserResponse,
)
from backend.services import AccountService, ReminderService, TaskService


class AccountController:
    def __init__(self, service: AccountService) -> None:
        self.service = service

    @staticmethod
    def _session(result: dict) -> SessionResponse:
        return SessionResponse(**{**result, "user": user_data(result["user"])})

    def register(self, data: RegisterRequest) -> SessionResponse:
        return self._session(self.service.register(data.model_dump()))

    def login(self, data: LoginRequest) -> SessionResponse:
        return self._session(self.service.login(data.username, data.password))

    def logout(self, token: str) -> None:
        self.service.logout(token)

    def verify_current_password(self, user: User, password: str) -> None:
        self.service.verify_current_password(user, password)

    def me(self, token: str) -> UserResponse:
        return UserResponse(**user_data(self.service.current_user(token)))

    def edit_account(self, user: User, data: EditAccountRequest, token: str) -> UserResponse:
        result = self.service.edit_account(user, data.model_dump(exclude_unset=True), token)
        return UserResponse(**user_data(result))

    def delete_account(self, user: User, data: DeleteAccountRequest) -> None:
        self.service.delete_account(user, data.password)

    def recovery_question(self, username: str) -> dict[str, str]:
        return {"security_question": self.service.recovery_question(username)}

    def reset_password(self, data: PasswordResetRequest) -> None:
        self.service.reset_password(data.model_dump())


class TaskController:
    def __init__(self, tasks: TaskService, reminders: ReminderService) -> None:
        self.tasks = tasks
        self.reminders = reminders

    def list_tasks(self, user: User, view: str, query: str, sort: str,
                   completion: str) -> list[TaskResponse]:
        tasks = self.tasks.list_tasks(user, view, query, completion, sort)
        return [TaskResponse(**task_data(task)) for task in tasks]

    def get_task(self, user: User, item_id: int) -> TaskResponse:
        return TaskResponse(**task_data(self.tasks.get_task(user, item_id)))

    def create_task(self, user: User, data: CreateTaskRequest) -> TaskResponse:
        return TaskResponse(**task_data(self.tasks.create_task(user, data.model_dump())))

    def update_task(self, user: User, item_id: int, data: UpdateTaskRequest) -> TaskResponse:
        return TaskResponse(**task_data(self.tasks.update_task(user, item_id, data.model_dump(exclude_unset=True))))

    def delete_task(self, user: User, item_id: int) -> None:
        self.tasks.delete_task(user, item_id)

    def restore_task(self, user: User, item_id: int) -> TaskResponse:
        return TaskResponse(**task_data(self.tasks.restore_task(user, item_id)))

    def empty_deleted(self, user: User) -> dict[str, int]:
        return {"deleted_count": self.tasks.empty_deleted(user)}

    def list_subtasks(self, user: User, task_id: int) -> list[SubtaskResponse]:
        task = self.tasks.get_task(user, task_id)
        return [SubtaskResponse(**subtask_data(child)) for child in task.subtasks]

    def get_subtask(self, user: User, item_id: int) -> SubtaskResponse:
        return SubtaskResponse(**subtask_data(self.tasks.get_subtask(user, item_id)))

    def add_subtask(self, user: User, task_id: int, data: CreateSubtaskRequest) -> bool:
        return self.tasks.add_subtask(user, task_id, data.model_dump())

    def edit_subtask(self, user: User, item_id: int, data: UpdateSubtaskRequest) -> bool:
        return self.tasks.edit_subtask(user, item_id, data.model_dump(exclude_unset=True))

    def delete_subtask(self, user: User, item_id: int) -> None:
        self.tasks.delete_subtask(user, item_id)

    def set_reminder(self, user: User, item_id: int, target_type: str, data: ReminderRequest) -> bool:
        item = self.tasks.get_task(user, item_id) if target_type == "task" else self.tasks.get_subtask(user, item_id)
        return self.reminders.set_reminder(user, item, data.model_dump())

    def edit_reminder(self, user: User, item_id: int, data: ReminderRequest) -> bool:
        return self.reminders.edit_reminder(user, item_id, data.model_dump())

    def delete_reminder(self, user: User, item_id: int) -> None:
        self.reminders.delete_reminder(user, item_id)

    def export_tasks(self, user: User) -> str:
        return self.tasks.export_tasks(user)
