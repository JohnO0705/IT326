"""The interface shared by Task and Subtask in the class diagram."""

from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from Reminder import Reminder

from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from Reminder import Reminder


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def check_title(title: str) -> str:
    title = title.strip()
    if not 1 <= len(title) <= 200:
        raise ValueError("A title must contain between 1 and 200 characters.")
    return title


class ITask(ABC):
    def __init__(self, title: str, userId: int, description: str = "") -> None:
        self.id: int | None = None
        self.userId: int = userId
        self.title: str = check_title(title)
        self.description: str = description
        self.isCompleted: bool = False
        self.isPinned: bool = False
        self.isHidden: bool = False
        self.isDeleted: bool = False
        self.createdAt: datetime = utc_now()
        self.updatedAt: datetime = self.createdAt
        self.deletedAt: datetime | None = None
        self.expiresAt: datetime | None = None
        self.reminder: "Reminder | None" = None

    @property
    @abstractmethod
    def kind(self) -> str:
        raise NotImplementedError

    def changeTitle(self, title: str) -> None:
        self.title = check_title(title)
        self.updatedAt = utc_now()

    def changeDescription(self, text: str) -> None:
        if len(text) > 10000:
            raise ValueError("Keep descriptions under 10,000 characters.")
        self.description = text
        self.updatedAt = utc_now()

    def setCompleted(self, value: bool) -> None:
        self.isCompleted = value
        self.updatedAt = utc_now()

    def setPinned(self, value: bool) -> None:
        self.isPinned = value
        self.updatedAt = utc_now()

    def setHidden(self, value: bool) -> None:
        self.isHidden = value
        self.updatedAt = utc_now()

    def markDeleted(self, now: datetime) -> None:
        self.isDeleted = True
        self.deletedAt = now
        self.expiresAt = now + timedelta(days=7)
        self.updatedAt = now

    def restore(self, now: datetime) -> None:
        if not self.isDeleted:
            raise ValueError("This task is already in your task list.")
        if self.expiresAt and self.expiresAt <= now:
            raise ValueError("This task's seven-day recovery period has ended.")
        self.isDeleted = False
        self.isHidden = False
        self.deletedAt = None
        self.expiresAt = None
        self.updatedAt = now

    def addReminder(self, date: datetime, email: str) -> bool:
        if self.reminder is not None:
            return False
        from Reminder import Reminder

        self.reminder = Reminder(self, date, email)
        self.updatedAt = utc_now()
        return True

    def editReminder(self, date: datetime, email: str) -> bool:
        if self.reminder is None:
            return False
        self.reminder.reschedule(date)
        self.reminder.changeRecipient(email)
        self.updatedAt = utc_now()
        return True

    def deleteReminder(self) -> bool:
        if self.reminder is None:
            return False
        self.reminder = None
        self.updatedAt = utc_now()
        return True

def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def check_title(title: str) -> str:
    title = title.strip()
    if not 1 <= len(title) <= 200:
        raise ValueError("A title must contain between 1 and 200 characters.")
    return title


class ITask(ABC):
    def __init__(self, title: str, userId: int, description: str = "") -> None:
        self.id: int | None = None
        self.userId: int = userId
        self.title: str = check_title(title)
        self.description: str = description
        self.isCompleted: bool = False
        self.isPinned: bool = False
        self.isHidden: bool = False
        self.isDeleted: bool = False
        self.createdAt: datetime = utc_now()
        self.updatedAt: datetime = self.createdAt
        self.deletedAt: datetime | None = None
        self.expiresAt: datetime | None = None
        self.reminder: "Reminder | None" = None

    @property
    @abstractmethod
    def kind(self) -> str:
        raise NotImplementedError

    def changeTitle(self, title: str) -> None:
        self.title = check_title(title)
        self.updatedAt = utc_now()

    def changeDescription(self, text: str) -> None:
        if len(text) > 10000:
            raise ValueError("Keep descriptions under 10,000 characters.")
        self.description = text
        self.updatedAt = utc_now()

    def setCompleted(self, value: bool) -> None:
        self.isCompleted = value
        self.updatedAt = utc_now()

    def setPinned(self, value: bool) -> None:
        self.isPinned = value
        self.updatedAt = utc_now()

    def setHidden(self, value: bool) -> None:
        self.isHidden = value
        self.updatedAt = utc_now()

    def markDeleted(self, now: datetime) -> None:
        self.isDeleted = True
        self.deletedAt = now
        self.expiresAt = now + timedelta(days=7)
        self.updatedAt = now

    def restore(self, now: datetime) -> None:
        if not self.isDeleted:
            raise ValueError("This task is already in your task list.")
        if self.expiresAt and self.expiresAt <= now:
            raise ValueError("This task's seven-day recovery period has ended.")
        self.isDeleted = False
        self.isHidden = False
        self.deletedAt = None
        self.expiresAt = None
        self.updatedAt = now

    def addReminder(self, date: datetime, email: str) -> bool:
        if self.reminder is not None:
            return False
        from Reminder import Reminder

        self.reminder = Reminder(self, date, email)
        self.updatedAt = utc_now()
        return True

    def editReminder(self, date: datetime, email: str) -> bool:
        if self.reminder is None:
            return False
        self.reminder.reschedule(date)
        self.reminder.changeRecipient(email)
        self.updatedAt = utc_now()
        return True

    def deleteReminder(self) -> bool:
        if self.reminder is None:
            return False
        self.reminder = None
        self.updatedAt = utc_now()
        return True

    from Reminder import Reminder


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ITask(ABC):
    @classmethod
    @abstractmethod
    def makeTask(cls, title: str, **kwargs):
        """Create a task-like object."""

    @abstractmethod
    def editTask(self, title: str, description: str = "") -> None:
        """Change its editable details."""

    @abstractmethod
    def deleteTask(self) -> None:
        """Delete the task-like object."""

    @abstractmethod
    def setReminder(self, reminder: "Reminder") -> None:
        """Attach one reminder."""

    @abstractmethod
    def editReminder(self, reminder_date: datetime, email: str) -> None:
        """Change an attached reminder."""

    @abstractmethod
    def deleteReminder(self) -> None:
        """Remove an attached reminder."""


def check_title(title: str) -> str:
    title = title.strip()
    if not title or len(title) > 200:
        raise ValueError("A title must contain between 1 and 200 characters.")
    return title
