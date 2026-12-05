import json
from typing import cast
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import ProxyHandler, Request, build_opener


class ApiError(Exception):
    def __init__(self, message: str, status_code: int | None = None, *,
                 field_errors: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.status_code: int | None = status_code
        self.field_errors = field_errors or {}


class ApiClient:
    def __init__(self, base_url: str) -> None:
        self.base_url: str = base_url.rstrip("/")
        address = urlparse(self.base_url)
        if address.scheme not in {"http", "https"} or not address.hostname:
            raise ValueError("Enter an API address beginning with http:// or https://.")
        local = address.hostname in {"127.0.0.1", "localhost", "::1"}
        self.opener = build_opener(ProxyHandler({})) if local else build_opener()
        self.token: str | None = None
        self.hidden_tasks_token: str | None = None

    def request(self, method: str, path: str, data: dict | None = None,
                params: dict | None = None) -> object:
        url = self.base_url + path
        if params:
            url += "?" + urlencode(params)
        headers = {"Accept": "application/json", "User-Agent": "TaskBuddy-Desktop/1.0"}
        payload = None
        if data is not None:
            headers["Content-Type"] = "application/json"
            payload = json.dumps(data).encode("utf-8")
        request = Request(url, data=payload, headers=headers, method=method)
        if self.token:
            request.add_unredirected_header("Authorization", "Bearer " + self.token)
            if self.hidden_tasks_token:
                request.add_unredirected_header("X-TaskBuddy-Hidden-Token", self.hidden_tasks_token)
        try:
            with self.opener.open(request, timeout=12) as response:
                body = response.read()
                return json.loads(body.decode("utf-8")) if body else None
        except HTTPError as error:
            field_errors = {}
            try:
                detail = json.loads(error.read().decode("utf-8")).get("detail", "The request could not finish.")
                if isinstance(detail, list):
                    lines = []
                    for item in detail:
                        location = item.get("loc", [])
                        field = str(location[-1]).replace("_", " ").capitalize() if location else "Details"
                        message = item.get("msg", "Check this value.").removeprefix("Value error, ")
                        if len(location) == 2 and location[0] == "body":
                            field_errors.setdefault(str(location[1]), message)
                        if len(lines) < 3:
                            lines.append(f"{field}: {message}")
                    detail = "\n".join(lines)
            except (ValueError, UnicodeDecodeError, AttributeError):
                detail = "The server could not finish the request. Please try again."
            raise ApiError(str(detail), error.code, field_errors=field_errors) from None
        except (URLError, TimeoutError, ConnectionError, OSError):
            raise ApiError(
                "Could not reach the TaskBuddy server. Make sure the backend is running "
                "and the API address is correct."
            ) from None
        except ValueError:
            raise ApiError("The server returned an unreadable response. Check the API address.") from None

    def health(self) -> dict:
        return cast(dict, self.request("GET", "/health"))

    def login(self, username: str, password: str) -> dict:
        result = cast(dict, self.request("POST", "/auth/login", {"username": username, "password": password}))
        self.token = result["access_token"]
        self.hidden_tasks_token = None
        return result

    def register(self, details: dict) -> dict:
        result = cast(dict, self.request("POST", "/auth/register", details))
        self.token = result["access_token"]
        self.hidden_tasks_token = None
        return result

    def logout(self) -> None:
        try:
            self.request("POST", "/auth/logout")
        finally:
            self.token = None
            self.hidden_tasks_token = None

    def unlock_hidden_tasks(self, password: str) -> str:
        result = cast(dict, self.request("POST", "/auth/hidden-tasks", {"password": password}))
        return result["unlock_token"]

    def lock_hidden_tasks(self) -> None:
        self.hidden_tasks_token = None
        self.request("DELETE", "/auth/hidden-tasks")

    def tasks(self, params: dict) -> list[dict]:
        return cast(list[dict], self.request("GET", "/tasks", params=params))

    def create_task(self, title: str, description: str) -> dict:
        return cast(dict, self.request("POST", "/tasks", {"title": title, "description": description}))

    def update_task(self, task_id: int, changes: dict) -> dict:
        return cast(dict, self.request("PATCH", f"/tasks/{task_id}", changes))

    def delete_task(self, task_id: int) -> None:
        self.request("DELETE", f"/tasks/{task_id}")

    def restore_task(self, task_id: int) -> dict:
        return cast(dict, self.request("POST", f"/tasks/{task_id}/restore"))

    def empty_deleted(self) -> dict[str, int]:
        return cast(dict[str, int], self.request("DELETE", "/tasks/deleted"))

    def me(self) -> dict:
        return cast(dict, self.request("GET", "/users/me"))

    def edit_account(self, details: dict) -> dict:
        return cast(dict, self.request("PATCH", "/users/me", details))

    def delete_account(self, password: str) -> None:
        self.request("DELETE", "/users/me", {"password": password})
        self.token = None
        self.hidden_tasks_token = None

    def recovery_question(self, username: str) -> dict:
        return cast(dict, self.request("GET", "/auth/recovery-question", params={"username": username}))

    def reset_password(self, details: dict) -> None:
        self.request("POST", "/auth/reset-password", details)

    def subtasks(self, task_id: int) -> list[dict]:
        return cast(list[dict], self.request("GET", f"/tasks/{task_id}/subtasks"))

    def create_subtask(self, task_id: int, data: dict) -> bool:
        return cast(bool, self.request("POST", f"/tasks/{task_id}/subtasks", data))

    def update_subtask(self, subtask_id: int, data: dict) -> bool:
        return cast(bool, self.request("PATCH", f"/subtasks/{subtask_id}", data))

    def delete_subtask(self, subtask_id: int) -> None:
        self.request("DELETE", f"/subtasks/{subtask_id}")

    def set_reminder(self, target_type: str, item_id: int, data: dict) -> bool:
        path = "tasks" if target_type == "task" else "subtasks"
        return cast(bool, self.request("POST", f"/{path}/{item_id}/reminder", data))

    def update_reminder(self, reminder_id: int, data: dict) -> bool:
        return cast(bool, self.request("PATCH", f"/reminders/{reminder_id}", data))

    def delete_reminder(self, reminder_id: int) -> None:
        self.request("DELETE", f"/reminders/{reminder_id}")

    def export_tasks(self) -> dict:
        return cast(dict, self.request("GET", "/tasks/export"))
