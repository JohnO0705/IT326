from dataclasses import replace
from pathlib import Path
import secrets
import socket
import sys
from tempfile import TemporaryDirectory
import threading
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

import uvicorn

from backend.config import Settings, env_bool
from backend.main import create_app
from desktop.api_client import ApiClient, ApiError
from desktop.app import AdminTestAccount, TaskBuddyApp


def seed_test_workspace(url: str) -> AdminTestAccount:
    api = ApiClient(url)
    username = "admin_test"
    password = secrets.token_urlsafe(24)
    user = api.register({
        "username": username,
        "email": "admin-test@example.test",
        "password": password,
        "security_question": "What is the name of this app?",
        "security_answer": "TaskBuddy",
    })["user"]
    try:
        task = api.create_task("Try subtasks and reminders", "Edit this task or schedule a test reminder.")
        api.create_subtask(task["task_id"], {"title": "Try completing this subtask"})
        task = api.create_task("Pinned example", "Try unpinning or filtering tasks.")
        api.update_task(task["task_id"], {"is_pinned": True})
        task = api.create_task("Completed example", "Try reopening this task.")
        api.update_task(task["task_id"], {"is_completed": True})
        task = api.create_task("Hidden example", "Find this in Hidden tasks.")
        api.update_task(task["task_id"], {"is_hidden": True})
        task = api.create_task("Deleted example", "Restore this from Recently deleted.")
        api.delete_task(task["task_id"])
    finally:
        api.logout()
    return AdminTestAccount(user["user_id"], username, password)


def run_local(settings: Settings, *, admin_mode: bool = False) -> int:
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    server = uvicorn.Server(uvicorn.Config(create_app(settings), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[listener]), daemon=True)
    thread.start()
    print(f"TaskBuddy local database: {settings.sqlite_path}")
    print(f"Local API documentation: {url}/docs")
    local_http = build_opener(ProxyHandler({}))
    try:
        for _ in range(100):
            try:
                with local_http.open(url + "/health", timeout=0.3):
                    break
            except (OSError, URLError):
                if not thread.is_alive():
                    raise RuntimeError("The local API could not start. Check the messages above.")
                time.sleep(0.1)
        else:
            raise RuntimeError("The local API did not become ready.")
        account = seed_test_workspace(url) if admin_mode else None
        TaskBuddyApp(url, admin_test_account=account).mainloop()
        return 0
    except (ApiError, ValueError, RuntimeError) as error:
        print(str(error), file=sys.stderr)
        return 1
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        listener.close()


def main() -> int:
    settings = Settings.from_env()
    if not env_bool("TASKBUDDY_ADMIN_MODE", False):
        return run_local(settings)
    with TemporaryDirectory(prefix="taskbuddy-admin-") as directory:
        test_settings = replace(settings, sqlite_path=Path(directory) / "test-workspace.db")
        return run_local(test_settings, admin_mode=True)


if __name__ == "__main__":
    raise SystemExit(main())
