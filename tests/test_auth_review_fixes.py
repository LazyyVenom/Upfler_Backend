import hashlib
import json
import threading
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError


def register(client):
    suffix = uuid.uuid4().hex[:8]
    body = {
        "email": f"rf{suffix}@example.com",
        "username": f"rf{suffix}",
        "first_name": "Fix",
        "password": "password123",
    }
    response = client.post("/auth/register", json=body)
    assert response.status_code == 201, response.text
    return body, response.json()


def login(client, identifier, password):
    return client.post("/auth/login", json={"identifier": identifier, "password": password})


def bearer(tokens):
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def refresh(client, token):
    return post_json(client, "/auth/refresh-token", {"refresh_token": token})


def post_json(client, path, payload, method="POST", headers=None):
    return client.request(
        method,
        path,
        content=json.dumps(payload),
        headers={"content-type": "application/json", **(headers or {})},
    )


def watch_for(client, phone):
    response = client.post("/auth/device-token", json={"client": "watch"}, headers=bearer(phone))
    assert response.status_code == 200, response.text
    return response.json()


def alive(client, tokens):
    return client.get("/users/me", headers=bearer(tokens)).status_code == 200


@pytest.fixture()
def limits(app, monkeypatch):
    from app.core.rate_limit import limiter

    limiter.reset()
    monkeypatch.setattr(limiter, "enabled", True)
    yield limiter
    limiter.reset()


def test_client_ip_is_peer_address(app, limits):
    proxy = TestClient(app, client=("127.0.0.1", 50000), raise_server_exceptions=False)
    for index in range(10):
        login(proxy, f"x{index}", "wrong")
    response = proxy.post(
        "/auth/login",
        json={"identifier": "y", "password": "wrong"},
        headers={"X-Real-IP": "203.0.113.99"},
    )
    assert response.status_code == 429


def test_concurrent_rotation_and_logout_all_leave_nothing_active(client, db):
    from app.models.auth_tokens import RefreshToken
    from app.models.users import User

    body, _ = register(client)
    user_id = db.query(User.id).filter(User.username == body["username"]).scalar()
    for _ in range(8):
        tokens = login(client, body["username"], "password123").json()
        barrier = threading.Barrier(2)

        def rotate(token=tokens["refresh_token"], barrier=barrier):
            barrier.wait()
            refresh(client, token)

        def kill(headers=bearer(tokens), barrier=barrier):
            barrier.wait()
            client.post("/auth/logout-all", headers=headers)

        threads = [threading.Thread(target=rotate), threading.Thread(target=kill)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        db.expire_all()
        live = (
            db.query(RefreshToken)
            .filter(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .count()
        )
        assert live == 0


@pytest.mark.parametrize(
    "payload",
    [
        {"identifier": "a" * 255, "password": "password123"},
        {"identifier": "someone", "password": "p" * 257},
    ],
)
def test_login_fields_are_bounded(client, payload):
    assert client.post("/auth/login", json=payload).status_code == 422


def test_successful_logins_do_not_fill_identifier_bucket(client, limits, monkeypatch):
    from app.core import rate_limit

    monkeypatch.setattr(rate_limit.LOGIN_IP, "limit", 1000)
    body, _ = register(client)
    for _ in range(25):
        assert login(client, body["username"], "password123").status_code == 200


def test_failed_logins_lock_identifier_even_for_correct_password(client, limits, monkeypatch):
    from app.core import rate_limit

    monkeypatch.setattr(rate_limit.LOGIN_IP, "limit", 1000)
    body, _ = register(client)
    for _ in range(10):
        assert login(client, body["username"], "wrong-password").status_code == 401
    response = login(client, body["username"].upper(), "password123")
    assert response.status_code == 429
    assert response.headers["retry-after"]


def test_identifier_bucket_key_is_hashed(client, db, limits):
    from app.models.rate_limits import RateLimitHit

    login(client, "Someone@Example.com", "wrong")
    pairs = db.query(RateLimitHit.subject).filter(RateLimitHit.rule == "login-identifier-ip").all()
    assert [subject for (subject,) in pairs] == [
        hashlib.sha256(b"someone@example.com\ntestclient").hexdigest()
    ]
    accounts = db.query(RateLimitHit.subject).filter(RateLimitHit.rule == "login-account").all()
    assert [subject for (subject,) in accounts] == [
        hashlib.sha256(b"someone@example.com").hexdigest()
    ]


def test_phone_logout_revokes_its_watch(client):
    _, phone = register(client)
    watch = watch_for(client, phone)
    assert client.post("/auth/logout", json={"refresh_token": phone["refresh_token"]}).status_code == 204
    assert not alive(client, watch)
    assert refresh(client, watch["refresh_token"]).status_code == 401


def test_phone_refresh_reuse_revokes_its_watch(client):
    _, phone = register(client)
    watch = watch_for(client, phone)
    refresh(client, phone["refresh_token"])
    assert refresh(client, phone["refresh_token"]).status_code == 401
    assert refresh(client, watch["refresh_token"]).status_code == 401


def test_watch_survives_phone_rotation(client):
    _, phone = register(client)
    watch = watch_for(client, phone)
    rotated = refresh(client, phone["refresh_token"]).json()
    assert alive(client, watch)
    assert client.post("/auth/logout", json={"refresh_token": rotated["refresh_token"]}).status_code == 204
    assert not alive(client, watch)


def test_new_watch_token_revokes_previous_one(client):
    _, phone = register(client)
    first = watch_for(client, phone)
    second = watch_for(client, phone)
    assert not alive(client, first)
    assert refresh(client, first["refresh_token"]).status_code == 401
    assert alive(client, second)
    assert alive(client, phone)


def test_watch_rotation_keeps_parent_link(client):
    _, phone = register(client)
    watch = watch_for(client, phone)
    rotated = refresh(client, watch["refresh_token"]).json()
    client.post("/auth/logout", json={"refresh_token": phone["refresh_token"]})
    assert refresh(client, rotated["refresh_token"]).status_code == 401


def test_watch_logout_keeps_phone(client):
    _, phone = register(client)
    watch = watch_for(client, phone)
    client.post("/auth/logout", json={"refresh_token": watch["refresh_token"]})
    assert alive(client, phone)


def test_device_token_from_watch_session_is_403(client):
    _, phone = register(client)
    watch = watch_for(client, phone)
    response = client.post("/auth/device-token", json={"client": "watch"}, headers=bearer(watch))
    assert response.status_code == 403


def test_password_change_keeps_own_watch_and_drops_others(client):
    body, phone = register(client)
    own_watch = watch_for(client, phone)
    other_phone = login(client, body["username"], "password123").json()
    other_watch = watch_for(client, other_phone)
    response = client.post(
        "/users/me/password",
        json={"current_password": "password123", "new_password": "newpassword1"},
        headers=bearer(phone),
    )
    assert response.status_code == 204
    assert alive(client, phone) and alive(client, own_watch)
    assert not alive(client, other_phone) and not alive(client, other_watch)


SURROGATE = "\ud800"


@pytest.mark.parametrize("token", [SURROGATE, "abc" + SURROGATE, "a.b.c", "", "x" * 257])
def test_malformed_refresh_token_is_422(client, token):
    assert refresh(client, token).status_code == 422
    assert post_json(client, "/auth/logout", {"refresh_token": token}).status_code == 422


@pytest.mark.parametrize("code", [SURROGATE, "a.b", "x" * 257])
def test_malformed_google_code_is_422(client, code):
    response = post_json(client, "/auth/google/exchange", {"code": code, "code_verifier": "v" * 64})
    assert response.status_code == 422


@pytest.mark.parametrize(
    "payload",
    [
        {"identifier": SURROGATE, "password": "password123"},
        {"identifier": "someone", "password": SURROGATE},
    ],
)
def test_surrogate_login_is_422(client, payload):
    assert post_json(client, "/auth/login", payload).status_code == 422


def test_surrogate_text_field_is_422(client):
    _, tokens = register(client)
    response = post_json(
        client, "/users/me", {"bio": "hi" + SURROGATE}, method="PATCH", headers=bearer(tokens)
    )
    assert response.status_code == 422


def test_password_helpers_tolerate_surrogates():
    from app.core.security import hash_password, token_digest, verify_password

    hashed = hash_password("password123")
    assert verify_password(SURROGATE, hashed) is False
    assert len(token_digest(SURROGATE)) == 64


def test_environment_is_required(monkeypatch):
    from app.configs.config import Settings

    monkeypatch.delenv("ENVIRONMENT", raising=False)

    with pytest.raises(ValidationError, match="ENVIRONMENT"):
        Settings(
            _env_file=None,
            DATABASE_URL="postgresql://u:p@localhost:5432/db",
            SECRET_KEY="k" * 40,
            SESSION_SECRET_KEY="k" * 40,
            GOOGLE_OAUTH_CLIENT_ID="id",
            GOOGLE_OAUTH_CLIENT_SECRET="secret",
            GOOGLE_REDIRECT_URL="https://api.upfler.com/auth/google/callback",
        )


def test_rotation_purges_old_rows_for_user(client, db):
    from app.models.auth_tokens import RefreshToken
    from app.models.users import User

    body, tokens = register(client)
    user = db.query(User).filter(User.username == body["username"]).one()
    now = datetime.now(UTC)
    old_revoked = RefreshToken(
        user_id=user.id,
        family_id=uuid.uuid4(),
        token_hash=uuid.uuid4().hex * 2,
        auth_time=now - timedelta(days=40),
        expires_at=now + timedelta(days=1),
        revoked_at=now - timedelta(days=31),
    )
    expired = RefreshToken(
        user_id=user.id,
        family_id=uuid.uuid4(),
        token_hash=uuid.uuid4().hex * 2,
        auth_time=now - timedelta(days=40),
        expires_at=now - timedelta(seconds=1),
    )
    recent_revoked = RefreshToken(
        user_id=user.id,
        family_id=uuid.uuid4(),
        token_hash=uuid.uuid4().hex * 2,
        auth_time=now,
        expires_at=now + timedelta(days=10),
        revoked_at=now - timedelta(days=1),
    )
    db.add_all([old_revoked, expired, recent_revoked])
    db.commit()
    kept_id = recent_revoked.id
    gone = {old_revoked.id, expired.id}
    assert refresh(client, tokens["refresh_token"]).status_code == 200
    db.expire_all()
    ids = {row_id for (row_id,) in db.query(RefreshToken.id).filter(RefreshToken.user_id == user.id)}
    assert kept_id in ids
    assert not gone & ids


@pytest.mark.parametrize(
    "content_type",
    [
        "Application/JSON",
        "APPLICATION/JSON; charset=utf-8",
        "application/vnd.api+json",
        " application/json ;charset=UTF-8",
        "",
    ],
)
def test_surrogate_bypass_via_content_type_spelling_is_422(client, content_type):
    _, tokens = register(client)
    response = client.request(
        "PATCH",
        "/users/me",
        content=json.dumps({"bio": "hi" + SURROGATE}),
        headers={"content-type": content_type, **bearer(tokens)},
    )
    assert response.status_code == 422, response.text


def test_json_content_type_parsing():
    from app.core.request_guards import is_json_content_type

    assert is_json_content_type("Application/Json")
    assert is_json_content_type("application/problem+json; charset=utf-8")
    assert not is_json_content_type("text/plain")
    assert not is_json_content_type("multipart/form-data; boundary=json")
    assert not is_json_content_type("text/json+html")
