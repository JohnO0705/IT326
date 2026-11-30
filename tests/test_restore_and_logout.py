def test_restore_deleted_task(client, auth_headers, deleted_task_id):
    response = client.post(f"/tasks/{deleted_task_id}/restore", headers=auth_headers)

    assert response.status_code == 200
    active = client.get("/tasks", headers=auth_headers)
    assert active.status_code == 200
    assert [task["task_id"] for task in active.json()] == [deleted_task_id]
    assert client.get("/tasks", headers=auth_headers, params={"view": "deleted"}).json() == []


def test_logout(client, auth_headers):
    response = client.post("/auth/logout", headers=auth_headers)

    assert response.status_code == 204
    assert client.get("/users/me", headers=auth_headers).status_code == 401
