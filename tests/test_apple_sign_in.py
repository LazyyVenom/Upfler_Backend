import hashlib
import secrets
import time
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa

APPLE_ISSUER = "https://appleid.apple.com"
BUNDLE_ID = "com.upfler.app"
INVALID = "Invalid Apple credential"

APPLE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeJwks:
    def __init__(self):
        self.error = None

    def get_signing_key_from_jwt(self, token):
        if self.error is not None:
            raise self.error
        return SimpleNamespace(key=APPLE_KEY.public_key())


@pytest.fixture(autouse=True)
def jwks(monkeypatch):
    from app.services import apple_auth

    fake = FakeJwks()
    monkeypatch.setattr(apple_auth, "_jwks_client", lambda: fake)
    return fake


@pytest.fixture()
def posthog(monkeypatch):
    from app.core.observability import observability

    mock = MagicMock()
    monkeypatch.setattr(observability, "_client", mock)
    return mock


@pytest.fixture()
def apple_http(monkeypatch):
    from app.configs.config import settings
    from app.services import apple_auth

    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    monkeypatch.setattr(settings, "APPLE_TEAM_ID", "TEAM123456")
    monkeypatch.setattr(settings, "APPLE_KEY_ID", "KEY1234567")
    monkeypatch.setattr(settings, "APPLE_PRIVATE_KEY", type(settings.APPLE_PRIVATE_KEY)(pem))

    calls = []
    responses = {
        apple_auth.APPLE_TOKEN_URL: httpx.Response(200, json={"refresh_token": "apple-refresh"}),
        apple_auth.APPLE_REVOKE_URL: httpx.Response(200),
    }

    def post(url, data=None, timeout=None):
        calls.append((url, data))
        return responses[url]

    monkeypatch.setattr(apple_auth.httpx, "post", post)
    return SimpleNamespace(calls=calls, responses=responses, public_key=key.public_key())


def raw_nonce():
    return secrets.token_urlsafe(32)


def identity_token(raw, /, key=APPLE_KEY, **overrides):
    now = int(time.time())
    suffix = uuid.uuid4().hex[:8]
    claims = {
        "iss": APPLE_ISSUER,
        "aud": BUNDLE_ID,
        "exp": now + 600,
        "iat": now,
        "sub": f"001234.{suffix}.0101",
        "email": f"apple{suffix}@privaterelay.appleid.com",
        "email_verified": "true",
        "is_private_email": "true",
        "nonce": hashlib.sha256(raw.encode()).hexdigest(),
    }
    claims.update(overrides)
    claims = {name: value for name, value in claims.items() if value is not None}
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "test"}), claims


def sign_in(client, token, nonce, **extra):
    return client.post("/auth/apple", json={"identity_token": token, "nonce": nonce, **extra})


def me(client, body):
    return client.get("/users/me", headers={"Authorization": f"Bearer {body['access_token']}"})


def test_valid_token_creates_user_and_returns_session(client, db, posthog):
    from app.models.users import User

    nonce = raw_nonce()
    token, claims = identity_token(nonce)
    response = sign_in(client, token, nonce, first_name="Ada", last_name="Lovelace")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["token_type"] == "bearer"
    profile = me(client, body).json()
    assert profile["email"] == claims["email"]
    user = db.query(User).filter(User.apple_sub == claims["sub"]).one()
    assert (user.first_name, user.last_name) == ("Ada", "Lovelace")
    assert user.email_verified is True
    assert user.username
    refreshed = client.post("/auth/refresh-token", json={"refresh_token": body["refresh_token"]})
    assert refreshed.status_code == 200
    signups = [c for c in posthog.capture.call_args_list if c.args[0] == "user_signed_up"]
    assert len(signups) == 1
    assert signups[0].kwargs["distinct_id"] == str(user.id)
    assert signups[0].kwargs["properties"]["method"] == "apple"
    assert claims["email"] not in str(signups[0])


def test_returning_user_signs_in_by_sub_without_new_signup(client, db, posthog):
    from app.models.users import User

    nonce = raw_nonce()
    token, claims = identity_token(nonce)
    assert sign_in(client, token, nonce, first_name="Ada").status_code == 200

    nonce = raw_nonce()
    again, _ = identity_token(nonce, sub=claims["sub"], email=None, email_verified=None)
    response = sign_in(client, again, nonce)
    assert response.status_code == 200, response.text
    assert db.query(User).filter(User.apple_sub == claims["sub"]).count() == 1
    signups = [c for c in posthog.capture.call_args_list if c.args[0] == "user_signed_up"]
    assert len(signups) == 1


def test_new_user_without_name_gets_default(client, db):
    from app.models.users import User

    nonce = raw_nonce()
    token, claims = identity_token(nonce)
    assert sign_in(client, token, nonce).status_code == 200
    user = db.query(User).filter(User.apple_sub == claims["sub"]).one()
    assert user.first_name == "User"


@pytest.mark.parametrize(
    "overrides",
    [
        {"aud": "com.someone.else"},
        {"iss": "https://evil.example.com"},
        {"exp": int(time.time()) - 3600, "iat": int(time.time()) - 7200},
        {"nonce": hashlib.sha256(b"another-nonce").hexdigest()},
        {"nonce": None},
        {"sub": None},
    ],
)
def test_bad_claims_are_rejected(client, overrides):
    nonce = raw_nonce()
    token, _ = identity_token(nonce, **overrides)
    response = sign_in(client, token, nonce)
    assert response.status_code == 401
    assert response.json()["detail"] == INVALID


def test_raw_nonce_must_match_not_its_hash(client):
    nonce = raw_nonce()
    token, claims = identity_token(nonce)
    response = sign_in(client, token, claims["nonce"])
    assert response.status_code == 401


def test_token_signed_by_unknown_key_is_rejected(client):
    nonce = raw_nonce()
    token, _ = identity_token(nonce, key=OTHER_KEY)
    assert sign_in(client, token, nonce).status_code == 401


def test_malformed_token_is_rejected(client, jwks):
    jwks.error = jwt.DecodeError("bad")
    assert sign_in(client, "not-a-jwt", raw_nonce()).status_code == 401


def test_jwks_outage_is_503(client, jwks):
    jwks.error = jwt.PyJWKClientConnectionError("down")
    nonce = raw_nonce()
    token, _ = identity_token(nonce)
    assert sign_in(client, token, nonce).status_code == 503


@pytest.mark.parametrize("nonce", ["short", "x" * 129, "bad nonce with spaces and enough length"])
def test_bad_nonce_shape_is_422(client, nonce):
    assert sign_in(client, "token", nonce).status_code == 422


def test_unverified_email_cannot_create_account(client):
    nonce = raw_nonce()
    token, _ = identity_token(nonce, email_verified="false")
    response = sign_in(client, token, nonce)
    assert response.status_code == 400


def test_missing_email_cannot_create_account(client):
    nonce = raw_nonce()
    token, _ = identity_token(nonce, email=None, email_verified=None)
    assert sign_in(client, token, nonce).status_code == 400


def make_user(db, email, verified=True, **fields):
    from app.models.users import User

    user = User(
        first_name="Existing",
        username=f"ex{uuid.uuid4().hex[:8]}",
        email=email,
        email_verified=verified,
        **fields,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_links_to_existing_verified_account_by_email(client, db, posthog):
    from app.models.users import User

    email = f"link{uuid.uuid4().hex[:8]}@example.com"
    existing = make_user(db, email, google_sub=f"g-{uuid.uuid4().hex}")
    nonce = raw_nonce()
    token, claims = identity_token(nonce, email=email.upper())
    response = sign_in(client, token, nonce, first_name="Other")
    assert response.status_code == 200, response.text
    assert me(client, response.json()).json()["username"] == existing.username
    db.expire_all()
    linked = db.get(User, existing.id)
    assert linked.apple_sub == claims["sub"]
    assert linked.first_name == "Existing"
    assert not [c for c in posthog.capture.call_args_list if c.args[0] == "user_signed_up"]


def test_unverified_holder_releases_email_to_apple_sign_up(client, db):
    from app.models.users import User

    email = f"unv{uuid.uuid4().hex[:8]}@example.com"
    squatter = make_user(db, email, verified=False)
    nonce = raw_nonce()
    token, claims = identity_token(nonce, email=email)
    response = sign_in(client, token, nonce)
    assert response.status_code == 200, response.text
    profile = me(client, response.json()).json()
    assert profile["email"] == email
    assert profile["username"] != squatter.username
    db.expire_all()
    released = db.get(User, squatter.id)
    assert released.apple_sub is None
    assert released.email is None
    owner = db.query(User).filter(User.apple_sub == claims["sub"]).one()
    assert owner.email == email and owner.email_verified is True


def test_identity_token_cannot_be_replayed(client, db):
    from app.models.auth_tokens import AppleIdentityToken

    nonce = raw_nonce()
    token, _ = identity_token(nonce)
    assert sign_in(client, token, nonce).status_code == 200
    replay = sign_in(client, token, nonce)
    assert replay.status_code == 401
    assert replay.json() == {"detail": INVALID}
    digest = hashlib.sha256(token.encode()).hexdigest()
    row = db.get(AppleIdentityToken, digest)
    assert row is not None and row.expires_at is not None


def test_rejected_identity_token_is_not_recorded(client, db):
    from app.models.auth_tokens import AppleIdentityToken

    nonce = raw_nonce()
    token, _ = identity_token(nonce)
    assert sign_in(client, token, raw_nonce()).status_code == 401
    assert db.get(AppleIdentityToken, hashlib.sha256(token.encode()).hexdigest()) is None
    assert sign_in(client, token, nonce).status_code == 200


def test_expired_replay_records_are_purged(client, db):
    from datetime import UTC, datetime, timedelta

    from app.models.auth_tokens import AppleIdentityToken

    stale = AppleIdentityToken(
        token_hash="0" * 64, expires_at=datetime.now(UTC) - timedelta(days=1)
    )
    db.add(stale)
    db.commit()
    nonce = raw_nonce()
    token, _ = identity_token(nonce)
    assert sign_in(client, token, nonce).status_code == 200
    db.expire_all()
    assert db.get(AppleIdentityToken, "0" * 64) is None


def test_does_not_relink_account_owned_by_another_apple_id(client, db):
    email = f"own{uuid.uuid4().hex[:8]}@example.com"
    make_user(db, email, apple_sub=f"other-{uuid.uuid4().hex}")
    nonce = raw_nonce()
    token, _ = identity_token(nonce, email=email)
    assert sign_in(client, token, nonce).status_code == 409


def test_inactive_account_is_refused(client, db):
    from app.models.users import AccountStatus

    nonce = raw_nonce()
    token, claims = identity_token(nonce)
    make_user(db, claims["email"], apple_sub=claims["sub"], account_status=AccountStatus.SUSPENDED)
    assert sign_in(client, token, nonce).status_code == 403


def test_rate_limited(client, monkeypatch):
    from app.core.rate_limit import APPLE_IP, limiter

    monkeypatch.setattr(limiter, "enabled", True)
    for _ in range(APPLE_IP.limit):
        assert sign_in(client, "token", "short").status_code == 422
    response = sign_in(client, "token", "short")
    assert response.status_code == 429
    assert "Retry-After" in response.headers


def test_authorization_code_is_ignored_without_revocation_keys(client, db, monkeypatch):
    from app.models.users import User
    from app.services import apple_auth

    post = MagicMock()
    monkeypatch.setattr(apple_auth.httpx, "post", post)
    nonce = raw_nonce()
    token, claims = identity_token(nonce)
    assert sign_in(client, token, nonce, authorization_code="c.0.abc").status_code == 200
    post.assert_not_called()
    assert db.query(User).filter(User.apple_sub == claims["sub"]).one().apple_refresh_token is None


def test_authorization_code_is_exchanged_and_revoked_on_delete(client, db, apple_http):
    from app.models.users import User
    from app.services import apple_auth

    nonce = raw_nonce()
    token, claims = identity_token(nonce)
    response = sign_in(client, token, nonce, authorization_code="c.0.abc")
    assert response.status_code == 200, response.text
    user = db.query(User).filter(User.apple_sub == claims["sub"]).one()
    assert user.apple_refresh_token == "apple-refresh"
    user_id = user.id

    url, data = apple_http.calls[0]
    assert url == apple_auth.APPLE_TOKEN_URL
    assert data["code"] == "c.0.abc"
    assert data["client_id"] == BUNDLE_ID
    secret = jwt.decode(
        data["client_secret"], apple_http.public_key, algorithms=["ES256"], audience=APPLE_ISSUER
    )
    assert secret["iss"] == "TEAM123456"
    assert secret["sub"] == BUNDLE_ID
    assert jwt.get_unverified_header(data["client_secret"])["kid"] == "KEY1234567"

    deleted = client.request(
        "DELETE",
        "/users/me",
        headers={"Authorization": f"Bearer {response.json()['access_token']}"},
    )
    assert deleted.status_code == 204, deleted.text
    url, data = apple_http.calls[-1]
    assert url == apple_auth.APPLE_REVOKE_URL
    assert data["token"] == "apple-refresh"
    assert data["token_type_hint"] == "refresh_token"
    db.expire_all()
    assert db.get(User, user_id) is None


def test_failed_code_exchange_still_signs_in(client, db, apple_http):
    from app.services import apple_auth

    apple_http.responses[apple_auth.APPLE_TOKEN_URL] = httpx.Response(400, json={})
    nonce = raw_nonce()
    token, _ = identity_token(nonce)
    assert sign_in(client, token, nonce, authorization_code="c.0.abc").status_code == 200


def test_failed_revocation_does_not_block_deletion(client, apple_http):
    from app.services import apple_auth

    nonce = raw_nonce()
    token, _ = identity_token(nonce)
    response = sign_in(client, token, nonce, authorization_code="c.0.abc")
    apple_http.responses[apple_auth.APPLE_REVOKE_URL] = httpx.Response(500)
    deleted = client.request(
        "DELETE",
        "/users/me",
        headers={"Authorization": f"Bearer {response.json()['access_token']}"},
    )
    assert deleted.status_code == 204


def test_apple_ids_can_sign_up_again_after_deletion(client, db):
    from app.models.users import User

    nonce = raw_nonce()
    token, claims = identity_token(nonce)
    first = sign_in(client, token, nonce).json()
    first_id = db.query(User.id).filter(User.apple_sub == claims["sub"]).scalar()
    client.request(
        "DELETE", "/users/me", headers={"Authorization": f"Bearer {first['access_token']}"}
    )
    nonce = raw_nonce()
    again, _ = identity_token(nonce, sub=claims["sub"], email=claims["email"])
    assert sign_in(client, again, nonce).status_code == 200
    second_id = db.query(User.id).filter(User.apple_sub == claims["sub"]).scalar()
    assert second_id is not None
    assert second_id != first_id
