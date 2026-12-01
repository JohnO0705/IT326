def test_delete_task(client, auth_headers, task_id):
    response = client.delete(f"/tasks/{task_id}", headers=auth_headers)

    assert response.status_code == 204
    assert client.get("/tasks", headers=auth_headers).json() == []


def test_retrieve_recently_deleted_tasks(client, auth_headers, deleted_task_id):
    response = client.get("/tasks", headers=auth_headers, params={"view": "deleted"})

    assert response.status_code == 200
    assert [task["task_id"] for task in response.json()] == [deleted_task_id]
