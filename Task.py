from typing import TYPE_CHECKING

from ITask import ITask, utc_now

if TYPE_CHECKING:
    from Subtask import Subtask


class Task(ITask):
    def __init__(self, title: str, userId: int, description: str = "") -> None:
        super().__init__(title, userId, description)
        self.subtasks: list["Subtask"] = []

    @property
    def kind(self) -> str:
        return "task"

    def attachSubtask(self, child: "Subtask") -> None:
        if child.userId != self.userId:
            raise ValueError("A subtask must belong to its parent's owner.")
        if child not in self.subtasks:
            self.subtasks.append(child)
        child.parentTask = self
        if not child.isCompleted:
            self.isCompleted = False
        self.updatedAt = utc_now()

    def detachSubtask(self, child: "Subtask") -> None:
        self.subtasks.remove(child)
        self.updatedAt = utc_now()
