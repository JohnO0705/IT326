def test_hide_task(client, auth_headers, task_id):
    response = client.patch(f"/tasks/{task_id}", headers=auth_headers, json={"is_hidden": True})

    assert response.status_code == 200
    assert client.get("/tasks", headers=auth_headers).json() == []
    hidden = client.get("/tasks", headers=auth_headers, params={"view": "hidden"})
    assert hidden.status_code == 200
    assert [task["task_id"] for task in hidden.json()] == [task_id]


def test_unhide_task(client, auth_headers, task_id):
    path = f"/tasks/{task_id}"
    hidden = client.patch(path, headers=auth_headers, json={"is_hidden": True})
    assert hidden.status_code == 200
    assert hidden.json()["is_hidden"] is True

    response = client.patch(path, headers=auth_headers, json={"is_hidden": False})

    assert response.status_code == 200
    active = client.get("/tasks", headers=auth_headers)
    assert active.status_code == 200
    assert [task["task_id"] for task in active.json()] == [task_id]
    assert client.get("/tasks", headers=auth_headers, params={"view": "hidden"}).json() == []
