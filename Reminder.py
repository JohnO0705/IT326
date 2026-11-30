"""Reminder domain object; email delivery is a later milestone."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ITask import ITask


@dataclass
class Reminder:
    reminderId: int
    task: "ITask" = field(repr=False)
    reminderDate: datetimefrom datetime import datetime
from typing import TYPE_CHECKING

from ITask import ITask

if TYPE_CHECKING:
    from Subtask import Subtask
    from Task import Task


class Reminder:
    def __init__(self, task: ITask, reminderDate: datetime, email: str) -> None:
        self.id: int | None = None
        self._task: Task | None = None
        self._subtask: Subtask | None = None
        self.task = task
        self.reminderDate: datetime = reminderDate
        self.email: str = email.strip().lower()
        self.sentAt: datetime | None = None
        self._isSent: bool = False

    @property
    def task(self) -> ITask:
        target = self._task if self._task is not None else self._subtask
        if target is None:
            raise ValueError("The reminder has no task.")
        return target

    @task.setter
    def task(self, item: ITask) -> None:
        if item.kind == "task":
            self._task, self._subtask = item, None
        else:
            self._task, self._subtask = None, item

    def reschedule(self, date: datetime) -> None:
        self.reminderDate = date
        self.sentAt = None
        self._isSent = False

    def changeRecipient(self, email: str) -> None:
        self.email = email.strip().lower()
        self.sentAt = None
        self._isSent = False

    def markSent(self, at: datetime) -> None:
        self.sentAt = at
        self._isSent = True

    email: str
