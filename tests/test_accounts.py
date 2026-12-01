def test_create_account(client, account_details):
    response = client.post("/auth/register", json=account_details)

    assert response.status_code == 201
    account = response.json()
    headers = {"Authorization": f"Bearer {account['access_token']}"}
    signed_in = client.get("/users/me", headers=headers)
    assert signed_in.status_code == 200
    assert signed_in.json()["username"] == account_details["username"]


def test_login(client, account_details, registered_account):
    response = client.post(
        "/auth/login",
        json={"username": account_details["username"], "password": account_details["password"]},
    )

    assert response.status_code == 200
    session = response.json()
    assert session["user"]["user_id"] == registered_account["user"]["user_id"]
    headers = {"Authorization": f"Bearer {session['access_token']}"}
    assert client.get("/tasks", headers=headers).status_code == 200
