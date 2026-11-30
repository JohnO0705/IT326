from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime

from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from ITask import utc_now
from LoginSession import LoginSession
from Reminder import Reminder
from Subtask import Subtask
from Task import Task
from User import User
from backend.errors import ServiceError


class TaskBuddyRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self.session, self.session.begin():
            yield

    def add(self, entity: object) -> None:
        self.session.add(entity)
        self.save(entity)

    def save(self, entity: object) -> None:
        try:
            self.session.flush()
        except IntegrityError as error:
            if isinstance(entity, User):
                raise ServiceError("conflict", "That username is already in use.") from error
            raise

    def delete(self, entity: object) -> None:
        self.session.delete(entity)
        self.session.flush()

    def user_by_username(self, name: str) -> User | None:
        return self.session.scalar(select(User).where(User._usernameKey == name.strip().casefold()))

    def user_for_session(self, token_hash: str) -> User | None:
        return self.session.scalar(
            select(User).join(LoginSession, LoginSession.userId == User.id).where(
                LoginSession.tokenHash == token_hash, LoginSession.expiresAt > utc_now(),
            )
        )

    def delete_session(self, token_hash: str) -> None:
        self.session.execute(delete(LoginSession).where(LoginSession.tokenHash == token_hash))

    def delete_user_sessions(self, user_id: int, keep_hash: str | None = None) -> None:
        statement = delete(LoginSession).where(LoginSession.userId == user_id)
        if keep_hash:
            statement = statement.where(LoginSession.tokenHash != keep_hash)
        self.session.execute(statement)

    def delete_expired_sessions(self) -> None:
        self.session.execute(delete(LoginSession).where(LoginSession.expiresAt <= utc_now()))

    def tasks_for_user(self, user_id: int, view: str = "active") -> list[Task]:
        statement = select(Task).where(Task.userId == user_id)
        if view == "deleted":
            statement = statement.where(Task.isDeleted == True)
        elif view == "all":
            statement = statement.where(Task.isDeleted == False)
        else:
            statement = statement.where(Task.isDeleted == False, Task.isHidden == (view == "hidden"))
        return list(self.session.scalars(statement))

    def task_for_user(self, user_id: int, item_id: int) -> Task | None:
        return self.session.scalar(select(Task).where(Task.id == item_id, Task.userId == user_id))

    def subtask_for_user(self, user_id: int, item_id: int) -> Subtask | None:
        return self.session.scalar(select(Subtask).join(Subtask.parentTask).where(
            Subtask.id == item_id, Subtask.userId == user_id, Task.userId == user_id,
        ))

    def reminder_for_user(self, user_id: int, item_id: int) -> Reminder | None:
        return self.session.scalar(select(Reminder).where(
            Reminder.id == item_id,
            or_(
                Reminder._task.has(Task.userId == user_id),
                Reminder._subtask.has(
                    (Subtask.userId == user_id) & Subtask.parentTask.has(Task.userId == user_id),
                ),
            ),
        ))

    def due_reminders(self, now: datetime) -> list[Reminder]:
        parent = aliased(Task)
        statement = (
            select(Reminder)
            .outerjoin(Task, Reminder._task)
            .outerjoin(Subtask, Reminder._subtask)
            .outerjoin(parent, Subtask.parentTask)
            .where(
                Reminder._isSent == False, Reminder.reminderDate <= now,
                or_(
                    (Task.id.is_not(None)) & (Task.isDeleted == False) & (Task.isCompleted == False),
                    (Subtask.id.is_not(None)) & (Subtask.isDeleted == False) & (Subtask.isCompleted == False)
                    & (parent.isDeleted == False) & (parent.isCompleted == False),
                ),
            )
            .order_by(Reminder.reminderDate, Reminder.id).limit(100)
        )
        return list(self.session.scalars(statement))

    def purge_expired_tasks(self, user_id: int, now: datetime) -> int:
        expired = list(self.session.scalars(select(Task).where(
            Task.userId == user_id, Task.isDeleted == True, Task.expiresAt <= now,
        )))
        for task in expired:
            self.session.delete(task)
        self.session.flush()
        return len(expired)

    def empty_deleted(self, user_id: int) -> int:
        deleted = self.tasks_for_user(user_id, "deleted")
        for task in deleted:
            self.session.delete(task)
        self.session.flush()
        return len(deleted)
