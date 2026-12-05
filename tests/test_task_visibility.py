UNLOCK_PATH = "/auth/hidden-tasks"
UNLOCK_HEADER = "X-TaskBuddy-Hidden-Token"
HIDDEN = {"view": "hidden"}


def unlocked_headers(client, auth_headers, password):
    response = client.post(UNLOCK_PATH, headers=auth_headers, json={"password": password})
    assert response.status_code == 200, response.text
    return {**auth_headers, UNLOCK_HEADER: response.json()["unlock_token"]}


def test_hide_task(client, auth_headers, task_id, account_details):
    response = client.patch(f"/tasks/{task_id}", headers=auth_headers, json={"is_hidden": True})

    assert response.status_code == 200
    assert client.get("/tasks", headers=auth_headers).json() == []
    assert client.get("/tasks", headers=auth_headers, params=HIDDEN).status_code == 403
    wrong = client.post(UNLOCK_PATH, headers=auth_headers, json={"password": "Wrong password"})
    assert wrong.status_code == 403
    assert client.get("/tasks", headers=auth_headers, params=HIDDEN).status_code == 403

    unlocked = unlocked_headers(client, auth_headers, account_details["password"])
    hidden = client.get("/tasks", headers=unlocked, params=HIDDEN)
    assert hidden.status_code == 200
    assert [task["task_id"] for task in hidden.json()] == [task_id]


def test_unhide_task(client, auth_headers, task_id, account_details):
    path = f"/tasks/{task_id}"
    hidden = client.patch(path, headers=auth_headers, json={"is_hidden": True})
    assert hidden.status_code == 200
    assert hidden.json()["is_hidden"] is True
    assert client.patch(path, headers=auth_headers, json={"is_hidden": False}).status_code == 403

    unlocked = unlocked_headers(client, auth_headers, account_details["password"])
    response = client.patch(path, headers=unlocked, json={"is_hidden": False})

    assert response.status_code == 200
    active = client.get("/tasks", headers=auth_headers)
    assert active.status_code == 200
    assert [task["task_id"] for task in active.json()] == [task_id]
    assert client.get("/tasks", headers=unlocked, params=HIDDEN).json() == []


def test_hidden_task_details_and_export_require_unlock(client, auth_headers, task_id, account_details):
    path = f"/tasks/{task_id}"
    child = client.post(path + "/subtasks", headers=auth_headers, json={"title": "Private subtask"})
    assert child.status_code == 201
    child_id = client.get(path + "/subtasks", headers=auth_headers).json()[0]["subtask_id"]
    visible = client.post("/tasks", headers=auth_headers, json={"title": "Visible task"}).json()["task_id"]
    assert client.patch(path, headers=auth_headers, json={"is_hidden": True}).status_code == 200

    unlocked = unlocked_headers(client, auth_headers, account_details["password"])
    for route in (path, path + "/subtasks", f"/subtasks/{child_id}"):
        assert client.get(route, headers=auth_headers).status_code == 403
        assert client.get(route, headers=unlocked).status_code == 200
    locked_export = client.get("/tasks/export", headers=auth_headers).json()
    assert [task["task_id"] for task in locked_export["tasks"]] == [visible]
    unlocked_export = client.get("/tasks/export", headers=unlocked).json()
    assert {task["task_id"] for task in unlocked_export["tasks"]} == {task_id, visible}


def test_hidden_access_is_revoked_on_lock_and_logout(client, auth_headers, account_details):
    password = account_details["password"]
    assert client.post(UNLOCK_PATH, json={"password": password}).status_code == 401
    unlocked = unlocked_headers(client, auth_headers, password)
    second = client.post("/auth/login", json={"username": account_details["username"], "password": password})
    assert second.status_code == 200
    second_session = {**unlocked, "Authorization": "Bearer " + second.json()["access_token"]}
    assert client.get("/tasks", headers=second_session, params=HIDDEN).status_code == 403

    assert client.delete(UNLOCK_PATH, headers=auth_headers).status_code == 204
    assert client.get("/tasks", headers=unlocked, params=HIDDEN).status_code == 403
    unlocked_again = unlocked_headers(client, auth_headers, password)
    assert client.get("/tasks", headers=unlocked_again, params=HIDDEN).status_code == 200
    assert client.get("/tasks", headers=unlocked, params=HIDDEN).status_code == 403
    assert client.post("/auth/logout", headers=unlocked_again).status_code == 204
    assert client.get("/tasks", headers=unlocked_again, params=HIDDEN).status_code == 401
