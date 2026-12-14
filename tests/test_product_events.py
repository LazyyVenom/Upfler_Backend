import uuid
from unittest.mock import MagicMock

import pytest
from test_google_oauth_flow import browser, exchange, google, sign_in, user_info  # noqa: F401


@pytest.fixture()
def posthog(monkeypatch):
    from app.core.observability import observability

    mock = MagicMock()
    monkeypatch.setattr(observability, "_client", mock)
    return mock


def events(mock, name):
    return [call for call in mock.capture.call_args_list if call.args and call.args[0] == name]


def register_body():
    suffix = uuid.uuid4().hex[:8]
    return {
        "email": f"ev{suffix}@example.com",
        "username": f"ev{suffix}",
        "first_name": "Event",
        "password": "password123",
    }


def user_id(db, username):
    from app.models.users import User

    return str(db.query(User).filter(User.username == username).one().id)


def test_password_signup_emits_one_event(client, db, posthog):
    from app.configs.config import settings

    body = register_body()
    assert client.post("/auth/register", json=body).status_code == 201
    calls = events(posthog, "user_signed_up")
    assert len(calls) == 1
    kwargs = calls[0].kwargs
    assert kwargs["distinct_id"] == user_id(db, body["username"])
    assert kwargs["properties"] == {
        "environment": settings.POSTHOG_ENVIRONMENT,
        "method": "password",
    }


def test_failed_register_emits_nothing(client, posthog):
    body = register_body()
    assert client.post("/auth/register", json=body).status_code == 201
    posthog.reset_mock()
    assert client.post("/auth/register", json=body).status_code == 409
    assert client.post("/auth/register", json={**body, "password": "x"}).status_code == 422
    assert events(posthog, "user_signed_up") == []


def test_login_emits_no_signup(client, posthog):
    body = register_body()
    client.post("/auth/register", json=body)
    posthog.reset_mock()
    client.post("/auth/login", json={"identifier": body["username"], "password": "password123"})
    assert events(posthog, "user_signed_up") == []


def test_first_google_sign_in_emits_one_event(browser, client, db, google, posthog):  # noqa: F811
    from app.models.users import User

    info = user_info()
    assert exchange(client, *sign_in(browser, google, info)).status_code == 200
    assert exchange(client, *sign_in(browser, google, info)).status_code == 200
    calls = events(posthog, "user_signed_up")
    assert len(calls) == 1
    created = db.query(User).filter(User.google_sub == info["sub"]).one()
    assert calls[0].kwargs["distinct_id"] == str(created.id)
    assert calls[0].kwargs["properties"]["method"] == "google"
    assert info["email"] not in str(calls[0])


def test_google_email_collision_emits_nothing(browser, client, db, google, posthog):  # noqa: F811
    from app.models.users import User

    body = register_body()
    client.post("/auth/register", json=body)
    db.query(User).filter(User.username == body["username"]).update({User.email_verified: True})
    db.commit()
    posthog.reset_mock()
    response = exchange(client, *sign_in(browser, google, user_info(email=body["email"])))
    assert response.status_code == 409
    assert events(posthog, "user_signed_up") == []


def test_account_deleted_event(client, db, posthog):
    from app.configs.config import settings

    body = register_body()
    tokens = client.post("/auth/register", json=body).json()
    uid = user_id(db, body["username"])
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert client.request(
        "DELETE", "/users/me", json={"current_password": "wrong"}, headers=headers
    ).status_code == 403
    assert events(posthog, "account_deleted") == []
    assert client.request(
        "DELETE", "/users/me", json={"current_password": "password123"}, headers=headers
    ).status_code == 204
    calls = events(posthog, "account_deleted")
    assert len(calls) == 1
    assert calls[0].kwargs["distinct_id"] == uid
    assert calls[0].kwargs["properties"] == {
        "environment": settings.POSTHOG_ENVIRONMENT,
        "$process_person_profile": False,
    }


def test_posthog_failure_does_not_break_signup(client, posthog):
    posthog.capture.side_effect = RuntimeError("posthog down")
    assert client.post("/auth/register", json=register_body()).status_code == 201


def test_disabled_observability_is_noop(client, monkeypatch):
    from app.core.observability import observability

    monkeypatch.setattr(observability, "_client", None)
    observability.capture("user_signed_up", "someone", {"method": "password"})
    assert client.post("/auth/register", json=register_body()).status_code == 201
