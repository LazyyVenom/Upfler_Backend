import uuid

import pytest

VERIFY_PATH = "app.services.auth.id_token.verify_oauth2_token"
CLIENT_IDS = "android-client-id, ios-client-id"


@pytest.fixture()
def configured(monkeypatch):
    from app.configs.config import settings

    monkeypatch.setattr(settings, "GOOGLE_MOBILE_CLIENT_IDS", CLIENT_IDS)


def google_claims(**overrides):
    suffix = uuid.uuid4().hex[:8]
    claims = {
        "iss": "https://accounts.google.com",
        "aud": "android-client-id",
        "sub": f"sub-{suffix}",
        "email": f"{suffix}@example.com",
        "email_verified": True,
        "given_name": "Mobile",
        "family_name": "User",
    }
    claims.update(overrides)
    return claims


def stub_verify(monkeypatch, claims=None, error=None):
    calls = []

    def fake_verify(token, request, audience=None):
        calls.append(token)
        if error is not None:
            raise error
        return claims

    monkeypatch.setattr(VERIFY_PATH, fake_verify)
    return calls


def post_mobile(client, token="google-id-token"):
    return client.post("/auth/google/mobile", json={"id_token": token})


def test_mobile_login_unconfigured_returns_503(client, monkeypatch):
    from app.configs.config import settings

    monkeypatch.setattr(settings, "GOOGLE_MOBILE_CLIENT_IDS", "  ,  ")
    calls = stub_verify(monkeypatch, claims=google_claims())
    response = post_mobile(client)
    assert response.status_code == 503
    assert response.json()["detail"] == "Google sign-in is not configured"
    assert calls == []


def test_mobile_login_library_rejects_token_returns_401(client, configured, monkeypatch):
    stub_verify(monkeypatch, error=ValueError("Token expired"))
    response = post_mobile(client)
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid Google token"


def test_mobile_login_wrong_audience_returns_401(client, configured, monkeypatch):
    stub_verify(monkeypatch, claims=google_claims(aud="someone-elses-client-id"))
    response = post_mobile(client)
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid Google token"


def test_mobile_login_wrong_issuer_returns_401(client, configured, monkeypatch):
    stub_verify(monkeypatch, claims=google_claims(iss="https://evil.example.com"))
    response = post_mobile(client)
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid Google token"


def test_mobile_login_accepts_bare_google_issuer(client, configured, monkeypatch):
    stub_verify(monkeypatch, claims=google_claims(iss="accounts.google.com"))
    assert post_mobile(client).status_code == 200


def test_mobile_login_missing_email_returns_400(client, configured, monkeypatch):
    claims = google_claims()
    del claims["email"]
    stub_verify(monkeypatch, claims=claims)
    response = post_mobile(client)
    assert response.status_code == 400
    assert response.json()["detail"] == "No email found"


def test_mobile_login_unverified_email_returns_400(client, configured, monkeypatch):
    stub_verify(monkeypatch, claims=google_claims(email_verified=False))
    response = post_mobile(client)
    assert response.status_code == 400
    assert response.json()["detail"] == "Google account email is not verified"


def test_mobile_login_creates_new_user(client, configured, monkeypatch, db):
    from app.models.users import User

    claims = google_claims()
    stub_verify(monkeypatch, claims=claims)
    response = post_mobile(client)
    assert response.status_code == 200
    body = response.json()
    assert body["access_token"] and body["refresh_token"]
    assert body["token_type"] == "bearer"

    user = db.query(User).filter(User.email == claims["email"]).one()
    assert user.email_verified is True
    assert user.password_hash is None


def test_mobile_login_existing_password_user_keeps_identity(client, configured, monkeypatch, db):
    from app.models.users import User

    suffix = uuid.uuid4().hex[:8]
    email = f"{suffix}@example.com"
    registered = client.post(
        "/auth/register",
        json={
            "email": email,
            "username": f"u{suffix}",
            "first_name": "Test",
            "last_name": "User",
            "password": "password123",
        },
    )
    assert registered.status_code == 201, registered.text
    original_id = db.query(User).filter(User.email == email).one().id

    stub_verify(monkeypatch, claims=google_claims(email=email))
    response = post_mobile(client)
    assert response.status_code == 200, response.text

    db.expire_all()
    users = db.query(User).filter(User.email == email).all()
    assert [user.id for user in users] == [original_id]
    assert users[0].email_verified is True


def test_mobile_login_empty_id_token_returns_422(client, configured):
    assert post_mobile(client, token="").status_code == 422


def test_mobile_login_google_unreachable_returns_503(client, configured, monkeypatch):
    from google.auth.exceptions import TransportError

    stub_verify(monkeypatch, error=TransportError("certs unreachable"))
    response = post_mobile(client)
    assert response.status_code == 503
    assert response.json()["detail"] == "Google sign-in is temporarily unavailable"
