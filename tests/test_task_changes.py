def test_add_task(client, auth_headers):
    response = client.post("/tasks", headers=auth_headers, json={"title": "Finish report"})

    assert response.status_code == 201
    tasks = client.get("/tasks", headers=auth_headers)
    assert tasks.status_code == 200
    assert [task["title"] for task in tasks.json()] == ["Finish report"]


def test_edit_task(client, auth_headers, task_id):
    path = f"/tasks/{task_id}"
    response = client.patch(path, headers=auth_headers, json={"title": "Finish TaskBuddy report"})

    assert response.status_code == 200
    saved_task = client.get(path, headers=auth_headers)
    assert saved_task.status_code == 200
    assert saved_task.json()["title"] == "Finish TaskBuddy report"
