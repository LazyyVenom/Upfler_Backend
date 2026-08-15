import uuid

import pytest


def register(client, **overrides):
    suffix = uuid.uuid4().hex[:8]
    payload = {
        "email": f"{suffix}@example.com",
        "username": f"u{suffix}",
        "first_name": "Test",
        "last_name": "User",
        "password": "password123",
    }
    payload.update(overrides)
    return client.post("/auth/register", json=payload)


def test_register_returns_token_pair(client):
    response = register(client)
    assert response.status_code == 201
    body = response.json()
    assert body["access_token"] and body["refresh_token"]
    assert body["token_type"] == "bearer"


@pytest.mark.parametrize("password", ["", "short", "1234567"])
def test_register_rejects_weak_passwords(client, password):
    assert register(client, password=password).status_code == 422


def test_duplicate_registration_conflicts(client):
    suffix = uuid.uuid4().hex[:8]
    payload = {
        "email": f"{suffix}@example.com",
        "username": f"u{suffix}",
        "first_name": "Test",
        "last_name": "User",
        "password": "password123",
    }
    assert client.post("/auth/register", json=payload).status_code == 201
    assert client.post("/auth/register", json=payload).status_code == 409


def test_refresh_token_is_not_accepted_as_access_token(client):
    tokens = register(client).json()
    response = client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {tokens['refresh_token']}"},
    )
    assert response.status_code == 401


def test_access_token_is_not_accepted_at_refresh_endpoint(client):
    tokens = register(client).json()
    response = client.post(
        "/auth/refresh-token", json={"refresh_token": tokens["access_token"]}
    )
    assert response.status_code == 401


def test_refresh_token_rotates_successfully(client):
    tokens = register(client).json()
    response = client.post(
        "/auth/refresh-token", json={"refresh_token": tokens["refresh_token"]}
    )
    assert response.status_code == 200
    assert response.json()["access_token"]


def test_login_with_wrong_password_is_rejected(client):
    suffix = uuid.uuid4().hex[:8]
    client.post(
        "/auth/register",
        json={
            "email": f"{suffix}@example.com",
            "username": f"u{suffix}",
            "first_name": "Test",
            "last_name": "User",
            "password": "password123",
        },
    )
    response = client.post(
        "/auth/login", json={"identifier": f"u{suffix}", "password": "wrongpassword"}
    )
    assert response.status_code == 401
