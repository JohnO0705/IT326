from datetime import date, datetime
import json
from pathlib import Path
from tempfile import NamedTemporaryFile


TASK_DATES_PATH = Path(__file__).resolve().parents[1] / "data" / "desktop-due-dates.json"


def format_due_date(value: date) -> str:
    return f"{value.month:02d}/{value.day:02d}/{value.year:04d}"


def parse_due_date(value: str) -> str:
    if not value:
        return ""
    parsed = datetime.strptime(value, "%m/%d/%Y").date()
    if format_due_date(parsed) != value:
        raise ValueError("Use MM/DD/YYYY.")
    return parsed.isoformat()


class TaskDates:
    def __init__(self, path: Path | None) -> None:
        self.path = path
        try:
            self.dates = self._read()
        except (OSError, ValueError):
            self.dates = {}

    @staticmethod
    def _key(task: dict) -> str:
        created = task["created_at"].replace("Z", "+00:00")
        return f'{task["user_id"]}/{task["task_id"]}/{created}'

    def _read(self) -> dict[str, str]:
        if not self.path:
            return {}
        try:
            values = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        if not isinstance(values, dict) or not all(isinstance(value, str) for value in values.values()):
            raise ValueError("Invalid desktop due dates file.")
        return values

    def get(self, task: dict) -> str:
        return self.dates.get(self._key(task), "")

    def display(self, task: dict) -> str:
        value = self.get(task)
        if value:
            try:
                return format_due_date(date.fromisoformat(value))
            except ValueError:
                pass
        return ""

    def label(self, task: dict) -> str:
        value = self.display(task)
        return "Due " + value if value else "No due date"

    def save(self, task: dict, value: str) -> None:
        key = self._key(task)
        if self.dates.get(key, "") == value:
            return
        values = self._read() if self.path else self.dates.copy()
        if value:
            values[key] = value
        else:
            values.pop(key, None)
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            pending = None
            try:
                with NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent, delete=False) as file:
                    pending = Path(file.name)
                    json.dump(values, file, indent=2)
                pending.replace(self.path)
            finally:
                if pending:
                    pending.unlink(missing_ok=True)
        self.dates = values
