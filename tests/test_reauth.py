import uuid
from datetime import UTC, datetime, timedelta

import pytest

CONFIRM = {"detail": "Please confirm your password"}
SIGN_IN_AGAIN = {"detail": "Please sign in again"}


def password_user(client):
    suffix = uuid.uuid4().hex[:8]
    body = {
        "email": f"ra{suffix}@example.com",
        "username": f"ra{suffix}",
        "first_name": "Re",
        "password": "password123",
    }
    tokens = client.post("/auth/register", json=body).json()
    return body, tokens


def google_user(db, minutes_ago=0):
    from app.models.users import User
    from app.services.auth import issue_session

    suffix = uuid.uuid4().hex[:8]
    user = User(
        first_name="Goo",
        username=f"g{suffix}",
        email=f"g{suffix}@example.com",
        email_verified=True,
        google_sub=f"sub-{suffix}",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    auth_time = datetime.now(UTC) - timedelta(minutes=minutes_ago)
    return user, issue_session(db, user, auth_time=auth_time)


def bearer(tokens):
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def login(client, identifier, password):
    return client.post("/auth/login", json={"identifier": identifier, "password": password})


def change_password(client, tokens, **body):
    return client.post("/users/me/password", json=body, headers=bearer(tokens))


def delete(client, tokens, body=None):
    return client.request("DELETE", "/users/me", json=body, headers=bearer(tokens))


@pytest.mark.parametrize("current", [None, "wrong-password"])
def test_password_change_requires_current_password(client, current):
    body, tokens = password_user(client)
    payload = {"new_password": "newpassword1"}
    if current is not None:
        payload["current_password"] = current
    response = change_password(client, tokens, **payload)
    assert response.status_code == 403
    assert response.json() == CONFIRM
    assert login(client, body["username"], "password123").status_code == 200


def test_password_change_succeeds_and_revokes_other_families(client):
    body, tokens = password_user(client)
    other = login(client, body["username"], "password123").json()
    response = change_password(
        client, tokens, current_password="password123", new_password="newpassword1"
    )
    assert response.status_code == 204
    assert client.get("/users/me", headers=bearer(tokens)).status_code == 200
    assert client.post("/auth/refresh-token", json={"refresh_token": tokens["refresh_token"]}).status_code == 200
    assert client.get("/users/me", headers=bearer(other)).status_code == 401
    assert client.post("/auth/refresh-token", json={"refresh_token": other["refresh_token"]}).status_code == 401
    assert login(client, body["username"], "password123").status_code == 401
    assert login(client, body["username"], "newpassword1").status_code == 200


def test_google_user_sets_password_with_recent_sign_in(client, db):
    user, tokens = google_user(db, minutes_ago=2)
    response = change_password(client, tokens, new_password="newpassword1")
    assert response.status_code == 204
    assert client.get("/users/me", headers=bearer(tokens)).json()["has_password"] is True
    assert login(client, user.username, "newpassword1").status_code == 200


def test_google_user_stale_sign_in_cannot_set_password(client, db):
    _, tokens = google_user(db, minutes_ago=11)
    response = change_password(client, tokens, new_password="newpassword1")
    assert response.status_code == 403
    assert response.json() == SIGN_IN_AGAIN


def test_reauth_window_survives_refresh_but_not_beyond(client, db):
    _, tokens = google_user(db, minutes_ago=11)
    rotated = client.post("/auth/refresh-token", json={"refresh_token": tokens["refresh_token"]}).json()
    assert change_password(client, rotated, new_password="newpassword1").json() == SIGN_IN_AGAIN


def test_device_token_inherits_auth_time(client, db):
    _, tokens = google_user(db, minutes_ago=11)
    watch = client.post("/auth/device-token", json={"client": "watch"}, headers=bearer(tokens)).json()
    assert change_password(client, watch, new_password="newpassword1").json() == SIGN_IN_AGAIN


@pytest.mark.parametrize("current", [None, "wrong-password"])
def test_email_change_requires_current_password(client, current):
    _, tokens = password_user(client)
    payload = {"email": f"new{uuid.uuid4().hex[:8]}@example.com"}
    if current is not None:
        payload["current_password"] = current
    response = client.patch("/users/me", json=payload, headers=bearer(tokens))
    assert response.status_code == 403
    assert response.json() == CONFIRM


def test_email_change_with_password_succeeds(client):
    _, tokens = password_user(client)
    email = f"new{uuid.uuid4().hex[:8]}@example.com"
    response = client.patch(
        "/users/me",
        json={"email": email, "current_password": "password123"},
        headers=bearer(tokens),
    )
    assert response.status_code == 200, response.text
    assert response.json()["email"] == email


def test_unchanged_email_and_other_fields_need_no_password(client):
    body, tokens = password_user(client)
    response = client.patch(
        "/users/me",
        json={"email": body["email"].upper(), "bio": "hello"},
        headers=bearer(tokens),
    )
    assert response.status_code == 200
    assert response.json()["bio"] == "hello"


def test_google_user_email_change_recent_and_stale(client, db):
    _, fresh = google_user(db, minutes_ago=1)
    email = f"new{uuid.uuid4().hex[:8]}@example.com"
    assert client.patch("/users/me", json={"email": email}, headers=bearer(fresh)).status_code == 200

    _, stale = google_user(db, minutes_ago=30)
    response = client.patch(
        "/users/me", json={"email": f"x{uuid.uuid4().hex[:8]}@example.com"}, headers=bearer(stale)
    )
    assert response.status_code == 403
    assert response.json() == SIGN_IN_AGAIN


@pytest.mark.parametrize("body", [None, {}, {"current_password": "wrong-password"}])
def test_delete_requires_current_password(client, body):
    _, tokens = password_user(client)
    response = delete(client, tokens, body)
    assert response.status_code == 403
    assert response.json() == CONFIRM
    assert client.get("/users/me", headers=bearer(tokens)).status_code == 200


def test_delete_with_password_revokes_all_sessions(client):
    body, tokens = password_user(client)
    other = login(client, body["username"], "password123").json()
    assert delete(client, tokens, {"current_password": "password123"}).status_code == 204
    for session in (tokens, other):
        assert client.post("/auth/refresh-token", json={"refresh_token": session["refresh_token"]}).status_code == 401
        assert client.get("/users/me", headers=bearer(session)).status_code == 401


def test_google_user_delete_recent_and_stale(client, db):
    _, stale = google_user(db, minutes_ago=15)
    response = delete(client, stale)
    assert response.status_code == 403
    assert response.json() == SIGN_IN_AGAIN

    user, fresh = google_user(db, minutes_ago=0)
    user_id = user.id
    assert delete(client, fresh).status_code == 204
    db.expire_all()
    assert db.get(type(user), user_id) is None
