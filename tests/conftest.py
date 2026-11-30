import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app


@pytest.fixture
def client(tmp_path):
    settings = Settings(database_backend="sqlite", sqlite_path=tmp_path / "taskbuddy.db")
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture
def account_details():
    return {
        "username": "demo_student",
        "email": "demo@example.invalid",
        "password": "DemoPass123",
        "security_question": "What is your favorite color?",
        "security_answer": "Blue",
    }


@pytest.fixture
def registered_account(client, account_details):
    response = client.post("/auth/register", json=account_details)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def auth_headers(registered_account):
    return {"Authorization": f"Bearer {registered_account['access_token']}"}


@pytest.fixture
def task_id(client, auth_headers):
    response = client.post("/tasks", headers=auth_headers, json={"title": "Finish report"})
    assert response.status_code == 201, response.text
    return response.json()["task_id"]


@pytest.fixture
def deleted_task_id(client, auth_headers, task_id):
    response = client.delete(f"/tasks/{task_id}", headers=auth_headers)
    assert response.status_code == 204, response.text
    return task_id
