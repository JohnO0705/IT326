from ITask import ITask, utc_now
from Task import Task


class Subtask(ITask):
    def __init__(self, title: str, parentTask: Task, description: str = "",
                 orderPosition: int = 0) -> None:
        super().__init__(title, parentTask.userId, description)
        self.parentTask: Task = parentTask
        self.orderPosition: int = orderPosition

    @property
    def kind(self) -> str:
        return "subtask"

    def changeOrder(self, position: int) -> None:
        if position < 0:
            raise ValueError("A subtask position cannot be negative.")
        self.orderPosition = position
        self.updatedAt = utc_now()
