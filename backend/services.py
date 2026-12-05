"""Use cases work with domain objects and repositories, independent of HTTP."""

from datetime import datetime, timedelta
import hashlib
import json
import logging
import secrets
import smtplib
from threading import Event, Thread

from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError

from ITask import ITask, utc_now
from LoginSession import LoginSession
from Reminder import Reminder
from Subtask import Subtask
from Task import Task
from User import User
from backend.config import Settings
from backend.email_sender import EmailSender
from backend.errors import ServiceError
from backend.public_data import task_data
from backend.repository import TaskBuddyRepository

LOGGER = logging.getLogger("taskbuddy")
PASSWORD_HASH = PasswordHash.recommended()
DUMMY_HASH = PASSWORD_HASH.hash("unused-account-lookup-timing-value")


def normalize_answer(answer: str) -> str:
    return " ".join(answer.split()).casefold()


def require_hidden_access(unlocked: bool) -> None:
    if not unlocked:
        raise ServiceError("forbidden", "Unlock Hidden Tasks first.")


class AccountService:
    def __init__(self, repository: TaskBuddyRepository, settings: Settings) -> None:
        self.repository = repository
        self.settings = settings

    @staticmethod
    def _hash_password(password: str) -> str:
        return PASSWORD_HASH.hash(password)

    @staticmethod
    def _verify_password(password: str, password_hash: str) -> bool:
        try:
            return PASSWORD_HASH.verify(password, password_hash)
        except (ValueError, UnknownHashError):
            return False

    @staticmethod
    def _new_token() -> str:
        return secrets.token_urlsafe(32)

    @staticmethod
    def _token_hash(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def register(self, details: dict) -> dict:
        user = User(
            details["username"], details["email"], self._hash_password(details["password"]),
            details["security_question"], self._hash_password(normalize_answer(details["security_answer"])),
        )
        self.repository.add(user)
        return self._create_session(user)

    def login(self, username: str, password: str) -> dict:
        user = self.repository.user_by_username(username)
        valid = self._verify_password(password, user.passwordHash if user else DUMMY_HASH)
        if not user or not valid:
            raise ServiceError("unauthorized", "The username or password is incorrect.")
        return self._create_session(user)

    def _create_session(self, user: User) -> dict:
        token = self._new_token()
        expiry = utc_now() + timedelta(hours=self.settings.session_hours)
        self.repository.delete_expired_sessions()
        self.repository.add(LoginSession(self._token_hash(token), user.id, expiry))
        return {"access_token": token, "token_type": "bearer", "expires_at": expiry, "user": user}

    def current_user(self, token: str) -> User:
        user = self.repository.user_for_session(self._token_hash(token))
        if user is None:
            raise ServiceError("unauthorized", "Your session has ended. Please log in again.")
        return user

    def logout(self, token: str) -> None:
        self.repository.delete_session(self._token_hash(token))

    def verify_current_password(self, user: User, password: str) -> None:
        if not self._verify_password(password, user.passwordHash):
            raise ServiceError("forbidden", "The current password is incorrect.")

    def edit_account(self, user: User, changes: dict, token: str) -> User:
        if not self._verify_password(changes["current_password"], user.passwordHash):
            raise ServiceError("invalid", "The current password is incorrect.")
        if "username" in changes:
            user.changeUsername(changes["username"])
        if "email" in changes:
            user.changeEmail(changes["email"])
        if "new_password" in changes:
            user.changePasswordHash(self._hash_password(changes["new_password"]))
        if "security_question" in changes:
            answer_hash = self._hash_password(normalize_answer(changes["security_answer"]))
            user.setRecoveryQuestion(changes["security_question"], answer_hash)
        self.repository.save(user)
        if "new_password" in changes:
            self.repository.delete_user_sessions(user.id, keep_hash=self._token_hash(token))
        return user

    def delete_account(self, user: User, password: str) -> None:
        if not self._verify_password(password, user.passwordHash):
            raise ServiceError("invalid", "The password is incorrect. Your account was not deleted.")
        self.repository.delete(user)

    def recovery_question(self, username: str) -> str:
        user = self.repository.user_by_username(username)
        if user is None or not user.securityQuestion or not user.securityAnswerHash:
            raise ServiceError("not_found", "Recovery is not available for that username. For an older account, sign in and set a recovery question in Account settings first.")
        return user.securityQuestion

    def reset_password(self, details: dict) -> None:
        user = self.repository.user_by_username(details["username"])
        stored = user.securityAnswerHash if user and user.securityAnswerHash else DUMMY_HASH
        valid = self._verify_password(normalize_answer(details["security_answer"]), stored)
        if user is None or not user.securityAnswerHash or not valid:
            raise ServiceError("invalid", "The username or recovery answer is incorrect.")
        user.changePasswordHash(self._hash_password(details["new_password"]))
        self.repository.delete_user_sessions(user.id)
        self.repository.save(user)


class TaskService:
    def __init__(self, repository: TaskBuddyRepository, *, hidden_unlocked: bool = False) -> None:
        self.repository = repository
        self.hidden_unlocked = hidden_unlocked

    def list_tasks(self, user: User, view: str = "active", query: str = "",
                   completion: str = "all", sort: str = "newest") -> list[Task]:
        if view == "hidden":
            require_hidden_access(self.hidden_unlocked)
        self.repository.purge_expired_tasks(user.id, utc_now())
        tasks = self.repository.tasks_for_user(user.id, view)
        tasks = self.search_tasks(tasks, query)
        tasks = self.filter_tasks(tasks, completion)
        field = "title" if sort.startswith("title") else "createdAt"
        order = "ascending" if sort in {"oldest", "title_asc"} else "descending"
        return self.sort_tasks(tasks, field, order)

    def search_tasks(self, tasks: list[Task], query: str) -> list[Task]:
        query = query.strip().casefold()
        if not query:
            return tasks
        return [
            task for task in tasks
            if query in task.title.casefold() or query in (task.description or "").casefold()
        ]

    def filter_tasks(self, tasks: list[Task], completion: str) -> list[Task]:
        if completion == "all":
            return tasks
        return [task for task in tasks if task.isCompleted == (completion == "completed")]

    def sort_tasks(self, tasks: list[Task], field: str, order: str) -> list[Task]:
        if field == "title":
            ordered = sorted(tasks, key=lambda task: (task.title.casefold(), task.id),
                             reverse=order == "descending")
        else:
            ordered = sorted(tasks, key=lambda task: (task.createdAt, task.id),
                             reverse=order == "descending")
        return sorted(ordered, key=lambda task: not task.isPinned)

    def _ensure_owner(self, user: User, item: ITask) -> None:
        if item.userId != user.id:
            raise ServiceError("not_found", "That item could not be found.")

    def get_task(self, user: User, item_id: int) -> Task:
        self.repository.purge_expired_tasks(user.id, utc_now())
        item = self.repository.task_for_user(user.id, item_id)
        if item is None:
            raise ServiceError("not_found", "That task could not be found.")
        self._ensure_owner(user, item)
        if item.isHidden and not item.isDeleted:
            require_hidden_access(self.hidden_unlocked)
        return item

    def _active_task(self, user: User, item_id: int) -> Task:
        task = self.get_task(user, item_id)
        if task.isDeleted:
            raise ServiceError("conflict", "Restore this task before changing it.")
        return task

    def get_subtask(self, user: User, item_id: int) -> Subtask:
        self.repository.purge_expired_tasks(user.id, utc_now())
        child = self.repository.subtask_for_user(user.id, item_id)
        if child is None:
            raise ServiceError("not_found", "That subtask could not be found.")
        self._ensure_owner(user, child)
        self._active_task(user, child.parentTask.id)
        return child

    def create_task(self, user: User, data: dict) -> Task:
        task = Task(data["title"], user.id, data.get("description", ""))
        self.repository.add(task)
        return task

    def update_task(self, user: User, item_id: int, data: dict) -> Task:
        task = self._active_task(user, item_id)
        if data.get("is_completed") and any(not child.isCompleted for child in task.subtasks):
            raise ServiceError("conflict", "Complete this task's subtasks first.")
        if "title" in data:
            task.changeTitle(data["title"])
        if "description" in data:
            task.changeDescription(data["description"])
        for field, method in [("is_pinned", task.setPinned), ("is_hidden", task.setHidden), ("is_completed", task.setCompleted)]:
            if field in data:
                method(data[field])
        self.repository.save(task)
        return task

    def delete_task(self, user: User, item_id: int) -> None:
        task = self._active_task(user, item_id)
        task.markDeleted(utc_now())
        self.repository.save(task)

    def restore_task(self, user: User, item_id: int) -> Task:
        task = self.get_task(user, item_id)
        if not task.isDeleted:
            raise ServiceError("conflict", "This task is already in your task list.")
        task.restore(utc_now())
        self.repository.save(task)
        return task

    def empty_deleted(self, user: User) -> int:
        return self.repository.empty_deleted(user.id)

    @staticmethod
    def _order_children(parent: Task, child: Subtask, position: int) -> None:
        children = sorted((s for s in parent.subtasks if s is not child), key=lambda s: (s.orderPosition, s.id or 0))
        children.insert(min(position, len(children)), child)
        for index, item in enumerate(children):
            if item.orderPosition != index:
                item.changeOrder(index)
        parent.updatedAt = utc_now()

    def add_subtask(self, user: User, task_id: int, data: dict) -> bool:
        parent = self._active_task(user, task_id)
        position = data.get("order_position")
        if position is None:
            position = len(parent.subtasks)
        child = Subtask(data["title"], parent, data.get("description", ""), position)
        parent.attachSubtask(child)
        self._order_children(parent, child, position)
        self.repository.add(child)
        return True

    def edit_subtask(self, user: User, item_id: int, data: dict) -> bool:
        child = self.get_subtask(user, item_id)
        if "title" in data:
            child.changeTitle(data["title"])
        if "description" in data:
            child.changeDescription(data["description"])
        if "order_position" in data:
            self._order_children(child.parentTask, child, data["order_position"])
        if "is_completed" in data:
            child.setCompleted(data["is_completed"])
            if not child.isCompleted:
                child.parentTask.setCompleted(False)
        child.parentTask.updatedAt = utc_now()
        self.repository.save(child)
        return True

    def delete_subtask(self, user: User, item_id: int) -> None:
        child = self.get_subtask(user, item_id)
        parent = child.parentTask
        parent.detachSubtask(child)
        for index, item in enumerate(sorted(parent.subtasks, key=lambda s: (s.orderPosition, s.id))):
            if item.orderPosition != index:
                item.changeOrder(index)
        self.repository.save(parent)

    def export_tasks(self, user: User) -> str:
        tasks = self.repository.tasks_for_user(user.id, "all" if self.hidden_unlocked else "active")
        if not tasks:
            raise ServiceError("conflict", "There are no tasks to export.")
        return json.dumps(
            {"exported_at": utc_now(), "tasks": [task_data(t) for t in sorted(tasks, key=lambda t: t.id)]},
            default=lambda value: value.isoformat(), ensure_ascii=False, indent=2,
        )


class ReminderService:
    def __init__(self, repository: TaskBuddyRepository, sender: EmailSender, *,
                 hidden_unlocked: bool = False) -> None:
        self.repository = repository
        self.sender = sender
        self.hidden_unlocked = hidden_unlocked
        self.poll_seconds: int = 0
        self.running: bool = False
        self._stop = Event()
        self._thread: Thread | None = None

    def _ensure_owner(self, user: User, item: ITask) -> None:
        if item.userId != user.id:
            raise ServiceError("not_found", "That reminder could not be found.")
        parent = item.parentTask if isinstance(item, Subtask) else item
        if parent.isDeleted:
            raise ServiceError("conflict", "Restore the task before changing its reminder.")
        if parent.isHidden:
            require_hidden_access(self.hidden_unlocked)

    def set_reminder(self, user: User, item: ITask, data: dict) -> bool:
        self._ensure_owner(user, item)
        if not item.addReminder(data["reminder_date"], data["email"]):
            raise ServiceError("conflict", "This item already has a reminder. Edit it instead.")
        self.repository.add(item.reminder)
        return True

    def _get_reminder(self, user: User, item_id: int) -> Reminder:
        reminder = self.repository.reminder_for_user(user.id, item_id)
        if reminder is None:
            raise ServiceError("not_found", "That reminder could not be found.")
        self._ensure_owner(user, reminder.task)
        return reminder

    def edit_reminder(self, user: User, item_id: int, data: dict) -> bool:
        item = self._get_reminder(user, item_id).task
        changed = item.editReminder(data["reminder_date"], data["email"])
        if changed:
            self.repository.save(item)
        return changed

    def delete_reminder(self, user: User, item_id: int) -> None:
        item = self._get_reminder(user, item_id).task
        item.deleteReminder()
        self.repository.save(item)

    def send_due_reminders(self, now: datetime) -> int:
        sent = 0
        for reminder in self.repository.due_reminders(now):
            if self._stop.is_set():
                break
            item = reminder.task
            try:
                self.sender.send(
                    reminder.email, f"TaskBuddy reminder: {item.title}",
                    f"Reminder for your {item.kind}: {item.title}\n\n"
                    f"{item.description or ''}\n\nScheduled for {reminder.reminderDate.isoformat()} (UTC).",
                )
            except (OSError, smtplib.SMTPException):
                LOGGER.warning("A reminder could not be emailed; it will be retried.")
                continue
            reminder.markSent(utc_now())
            self.repository.save(reminder)
            sent += 1
        return sent

    def start_scheduler(self, interval_seconds: int) -> None:
        if self.running:
            return
        if interval_seconds <= 0:
            raise ValueError("The reminder check interval must be positive.")
        self.sender.settings.require_email_settings()
        self.poll_seconds = interval_seconds
        self._stop.clear()
        self.running = True
        self._thread = Thread(target=self._check_schedule, name="taskbuddy-reminders", daemon=True)
        self._thread.start()

    def _check_schedule(self) -> None:
        try:
            while not self._stop.is_set():
                try:
                    with self.repository.transaction():
                        self.send_due_reminders(utc_now())
                except Exception:
                    LOGGER.exception("The reminder check failed; it will be retried.")
                self._stop.wait(self.poll_seconds)
        finally:
            self.running = False

    def stop_scheduler(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
            self._thread = None
