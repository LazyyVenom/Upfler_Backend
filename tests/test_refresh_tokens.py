import hashlib
import time
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest


def register(client):
    suffix = uuid.uuid4().hex[:8]
    body = {
        "email": f"rt{suffix}@example.com",
        "username": f"rt{suffix}",
        "first_name": "Refresh",
        "last_name": "User",
        "password": "password123",
    }
    response = client.post("/auth/register", json=body)
    assert response.status_code == 201, response.text
    return body, response.json()


def login(client, body):
    response = client.post(
        "/auth/login", json={"identifier": body["username"], "password": body["password"]}
    )
    assert response.status_code == 200, response.text
    return response.json()


def refresh(client, token):
    return client.post("/auth/refresh-token", json={"refresh_token": token})


def bearer(tokens):
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def me(client, tokens):
    return client.get("/users/me", headers=bearer(tokens)).status_code


def claims(token):
    return jwt.decode(token, options={"verify_signature": False})


def test_login_returns_contract_pair(client):
    body, _ = register(client)
    tokens = login(client, body)
    assert tokens["token_type"] == "bearer"
    assert len(tokens["refresh_token"]) >= 43
    assert tokens["refresh_token"].count(".") == 0
    payload = claims(tokens["access_token"])
    assert {"sub", "exp", "iat", "auth_time"} <= set(payload)
    assert payload["exp"] - payload["iat"] == 15 * 60
    assert "id" not in payload


def test_access_token_header_is_hs256(client):
    _, tokens = register(client)
    assert jwt.get_unverified_header(tokens["access_token"])["alg"] == "HS256"


def test_refresh_token_stored_hashed_with_30_day_expiry(client, db):
    from app.models.auth_tokens import RefreshToken

    _, tokens = register(client)
    digest = hashlib.sha256(tokens["refresh_token"].encode()).hexdigest()
    row = db.query(RefreshToken).filter(RefreshToken.token_hash == digest).one()
    assert row.revoked_at is None and row.replaced_by_id is None
    lifetime = row.expires_at - row.created_at
    assert timedelta(days=29, hours=23) < lifetime <= timedelta(days=30, minutes=1)


def test_rotate_returns_new_pair(client):
    _, tokens = register(client)
    rotated = refresh(client, tokens["refresh_token"])
    assert rotated.status_code == 200, rotated.text
    pair = rotated.json()
    assert pair["refresh_token"] != tokens["refresh_token"]
    assert pair["token_type"] == "bearer"
    assert me(client, pair) == 200
    assert refresh(client, pair["refresh_token"]).status_code == 200


def test_rotation_keeps_original_auth_time(client):
    _, tokens = register(client)
    time.sleep(1.1)
    pair = refresh(client, tokens["refresh_token"]).json()
    assert claims(pair["access_token"])["auth_time"] == claims(tokens["access_token"])["auth_time"]


def test_reuse_revokes_whole_family(client):
    _, tokens = register(client)
    newest = refresh(client, tokens["refresh_token"]).json()
    reused = refresh(client, tokens["refresh_token"])
    assert reused.status_code == 401
    assert refresh(client, newest["refresh_token"]).status_code == 401
    assert me(client, newest) == 401


def test_reuse_does_not_touch_other_families(client):
    body, first = register(client)
    second = login(client, body)
    refresh(client, first["refresh_token"])
    assert refresh(client, first["refresh_token"]).status_code == 401
    assert refresh(client, second["refresh_token"]).status_code == 200


@pytest.mark.parametrize("token", ["garbage", "x" * 43, "a-b_c"])
def test_unknown_refresh_token_is_401(client, token):
    response = refresh(client, token)
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid refresh token"


def test_access_token_rejected_at_refresh(client):
    _, tokens = register(client)
    assert refresh(client, tokens["access_token"]).status_code == 422


def test_refresh_token_rejected_as_bearer(client):
    _, tokens = register(client)
    response = client.get(
        "/users/me", headers={"Authorization": f"Bearer {tokens['refresh_token']}"}
    )
    assert response.status_code == 401


def test_expired_refresh_token_is_401(client, db):
    from app.models.auth_tokens import RefreshToken

    _, tokens = register(client)
    digest = hashlib.sha256(tokens["refresh_token"].encode()).hexdigest()
    row = db.query(RefreshToken).filter(RefreshToken.token_hash == digest).one()
    row.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()
    assert refresh(client, tokens["refresh_token"]).status_code == 401


def test_logout_then_refresh_is_401(client):
    _, tokens = register(client)
    response = client.post("/auth/logout", json={"refresh_token": tokens["refresh_token"]})
    assert response.status_code == 204
    assert refresh(client, tokens["refresh_token"]).status_code == 401
    assert me(client, tokens) == 401


def test_logout_revokes_rotated_descendants(client):
    _, tokens = register(client)
    newest = refresh(client, tokens["refresh_token"]).json()
    assert client.post("/auth/logout", json={"refresh_token": newest["refresh_token"]}).status_code == 204
    assert refresh(client, newest["refresh_token"]).status_code == 401


@pytest.mark.parametrize("token", ["unknown-token", "x" * 64])
def test_logout_unknown_token_is_204(client, token):
    assert client.post("/auth/logout", json={"refresh_token": token}).status_code == 204


def test_logout_is_idempotent(client):
    _, tokens = register(client)
    for _ in range(2):
        response = client.post("/auth/logout", json={"refresh_token": tokens["refresh_token"]})
        assert response.status_code == 204


def test_logout_keeps_other_sessions(client):
    body, first = register(client)
    second = login(client, body)
    client.post("/auth/logout", json={"refresh_token": first["refresh_token"]})
    assert me(client, second) == 200
    assert refresh(client, second["refresh_token"]).status_code == 200


def test_logout_all_revokes_every_family(client):
    body, first = register(client)
    second = login(client, body)
    response = client.post("/auth/logout-all", headers=bearer(second))
    assert response.status_code == 204
    for tokens in (first, second):
        assert refresh(client, tokens["refresh_token"]).status_code == 401
        assert me(client, tokens) == 401


def test_logout_all_requires_bearer(client):
    assert client.post("/auth/logout-all").status_code == 401


def test_device_token_creates_independent_watch_family(client, db):
    from app.models.auth_tokens import RefreshToken

    _, phone = register(client)
    response = client.post("/auth/device-token", json={"client": "watch"}, headers=bearer(phone))
    assert response.status_code == 200, response.text
    watch = response.json()
    assert watch["access_token"] and watch["refresh_token"]
    assert me(client, watch) == 200

    digest = hashlib.sha256(watch["refresh_token"].encode()).hexdigest()
    row = db.query(RefreshToken).filter(RefreshToken.token_hash == digest).one()
    assert row.client == "watch"
    phone_sid = claims(phone["access_token"])["sid"]
    assert claims(watch["access_token"])["sid"] != phone_sid
    assert str(row.parent_family_id) == phone_sid
    assert refresh(client, watch["refresh_token"]).status_code == 200
    assert me(client, phone) == 200


def test_device_token_reuse_does_not_touch_phone(client):
    _, phone = register(client)
    watch = client.post("/auth/device-token", json={"client": "watch"}, headers=bearer(phone)).json()
    refresh(client, watch["refresh_token"])
    assert refresh(client, watch["refresh_token"]).status_code == 401
    assert refresh(client, phone["refresh_token"]).status_code == 200


@pytest.mark.parametrize("body", [{}, {"client": "phone"}, {"client": ""}])
def test_device_token_validates_client(client, body):
    _, phone = register(client)
    assert client.post("/auth/device-token", json=body, headers=bearer(phone)).status_code == 422


def test_device_token_requires_bearer(client):
    assert client.post("/auth/device-token", json={"client": "watch"}).status_code == 401


def test_inactive_user_cannot_refresh(client, db):
    from app.models.users import AccountStatus, User

    body, tokens = register(client)
    user = db.query(User).filter(User.username == body["username"]).one()
    user.account_status = AccountStatus.SUSPENDED
    db.commit()
    assert refresh(client, tokens["refresh_token"]).status_code == 401


def test_legacy_access_token_rejected_cleanly(client, db):
    from app.core.security import SECRET_KEY
    from app.models.users import User

    body, _ = register(client)
    user = db.query(User).filter(User.username == body["username"]).one()
    now = datetime.now(UTC)
    legacy = jwt.encode(
        {"id": str(user.id), "role": "USER", "ver": 0, "type": "access", "exp": now + timedelta(minutes=5), "iat": now},
        SECRET_KEY,
        algorithm="HS256",
    )
    response = client.get("/users/me", headers={"Authorization": f"Bearer {legacy}"})
    assert response.status_code == 401
    assert response.json()["detail"] == "Could not validate credentials"


def test_forged_access_token_rejected(client):
    _, tokens = register(client)
    payload = claims(tokens["access_token"])
    forged = jwt.encode(payload, "not-the-real-secret-but-long-enough-0000", algorithm="HS256")
    assert client.get("/users/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_expired_access_token_rejected(client):
    from app.core.security import create_access_token

    _, tokens = register(client)
    payload = claims(tokens["access_token"])
    expired = create_access_token(
        payload["sub"], payload["sid"], payload["auth_time"], expires_delta=timedelta(seconds=-1)
    )
    assert client.get("/users/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def _age_family(db, raw_refresh, days):
    from app.models.auth_tokens import RefreshToken

    digest = hashlib.sha256(raw_refresh.encode()).hexdigest()
    row = db.query(RefreshToken).filter(RefreshToken.token_hash == digest).one()
    db.query(RefreshToken).filter(RefreshToken.family_id == row.family_id).update(
        {RefreshToken.auth_time: datetime.now(UTC) - timedelta(days=days)}
    )
    db.commit()
    return row.family_id


def test_refresh_rejected_after_ninety_day_session(client, db):
    _, tokens = register(client)
    _age_family(db, tokens["refresh_token"], 91)
    assert refresh(client, tokens["refresh_token"]).status_code == 401
    assert me(client, tokens) == 401


def test_refresh_near_the_limit_is_capped_at_ninety_days(client, db):
    from app.models.auth_tokens import RefreshToken

    _, tokens = register(client)
    _age_family(db, tokens["refresh_token"], 80)
    rotated = refresh(client, tokens["refresh_token"])
    assert rotated.status_code == 200
    digest = hashlib.sha256(rotated.json()["refresh_token"].encode()).hexdigest()
    row = db.query(RefreshToken).filter(RefreshToken.token_hash == digest).one()
    assert row.expires_at <= row.auth_time + timedelta(days=90)
    assert row.expires_at - datetime.now(UTC) < timedelta(days=11)


def test_watch_session_ends_with_the_phone_login(client, db):
    _, phone = register(client)
    watch = client.post("/auth/device-token", json={"client": "watch"}, headers=bearer(phone))
    assert watch.status_code == 200
    _age_family(db, watch.json()["refresh_token"], 91)
    assert refresh(client, watch.json()["refresh_token"]).status_code == 401


def test_device_token_refused_for_stale_login(client, db):
    from app.core.security import create_access_token

    _, phone = register(client)
    family_id = _age_family(db, phone["refresh_token"], 91)
    sub = claims(phone["access_token"])["sub"]
    stale = create_access_token(
        sub, str(family_id), int((datetime.now(UTC) - timedelta(days=91)).timestamp())
    )
    response = client.post(
        "/auth/device-token", json={"client": "watch"}, headers={"Authorization": f"Bearer {stale}"}
    )
    assert response.status_code == 401
