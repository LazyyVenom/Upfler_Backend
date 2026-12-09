import base64
import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from authlib.integrations.starlette_client import OAuthError
from fastapi.responses import RedirectResponse
from fastapi.testclient import TestClient

GOOGLE_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth?state=test-state"
WEB_REDIRECT = "https://upfler.com/google-callback"
MOBILE_REDIRECT = "upfler://auth"
INVALID_CODE = "Invalid or expired code"
EMAIL_EXISTS = "An account with this email exists. Log in with your password."


class FakeGoogle:
    def __init__(self):
        self.sessions = []
        self.redirect_uris = []
        self.user_info = None
        self.error = None

    async def authorize_redirect(self, request, redirect_uri=None, **kwargs):
        request.session["_state_google_test-state"] = {"data": {"redirect_uri": redirect_uri}}
        self.sessions.append(dict(request.session))
        self.redirect_uris.append(redirect_uri)
        return RedirectResponse(GOOGLE_AUTHORIZE_URL, status_code=302)

    async def authorize_access_token(self, request, **kwargs):
        request.session.pop("_state_google_test-state", None)
        if self.error is not None:
            raise self.error
        return {"userinfo": self.user_info}


@pytest.fixture()
def google(monkeypatch):
    from app.routes.v1 import google_auth

    fake = FakeGoogle()
    monkeypatch.setattr(google_auth.oauth.google, "authorize_redirect", fake.authorize_redirect)
    monkeypatch.setattr(
        google_auth.oauth.google, "authorize_access_token", fake.authorize_access_token
    )
    return fake


@pytest.fixture()
def browser(app):
    return TestClient(
        app,
        base_url="https://testserver",
        follow_redirects=False,
        raise_server_exceptions=False,
    )


def make_verifier():
    return secrets.token_urlsafe(48)[:64]


def challenge_for(verifier):
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def user_info(**overrides):
    suffix = uuid.uuid4().hex[:8]
    info = {
        "sub": f"google-{suffix}",
        "email": f"sheet{suffix}@example.com",
        "email_verified": True,
        "given_name": "Sheet",
        "family_name": "User",
    }
    info.update(overrides)
    return info


def start(browser, platform="web", verifier=None):
    params = {"platform": platform, "code_challenge": challenge_for(verifier or make_verifier())}
    return browser.get("/auth/google/login", params=params)


def callback(browser):
    return browser.get("/auth/google/callback", params={"state": "test-state", "code": "g"})


def redirect_params(response, target):
    assert response.status_code == 302, response.text
    location = response.headers["location"]
    assert location.startswith(f"{target}?"), location
    return {key: values[0] for key, values in parse_qs(urlsplit(location).query).items()}


def sign_in(browser, google, info=None, platform="web"):
    verifier = make_verifier()
    google.user_info = info or user_info()
    start(browser, platform, verifier)
    target = WEB_REDIRECT if platform == "web" else MOBILE_REDIRECT
    params = redirect_params(callback(browser), target)
    assert set(params) == {"code"}
    return params["code"], verifier


def exchange(client, code, verifier, username=None):
    payload = {"code": code, "code_verifier": verifier}
    if username is not None:
        payload["username"] = username
    return client.post("/auth/google/exchange", json=payload)


def code_row(db, code):
    from app.models.auth_tokens import GoogleAuthCode

    digest = hashlib.sha256(code.encode()).hexdigest()
    return db.query(GoogleAuthCode).filter(GoogleAuthCode.code_hash == digest).one()


@pytest.mark.parametrize("platform", ["web", "mobile"])
def test_login_stores_flow_and_redirects_to_google(browser, google, platform):
    verifier = make_verifier()
    response = start(browser, platform, verifier)
    assert response.status_code == 302
    assert response.headers["location"] == GOOGLE_AUTHORIZE_URL
    flow = google.sessions[-1]["google_oauth_flow"]
    assert flow == {"platform": platform, "code_challenge": challenge_for(verifier)}
    assert google.redirect_uris[-1] == "http://localhost:8000/auth/google/callback"


@pytest.mark.parametrize(
    "params",
    [
        {"platform": "web"},
        {"code_challenge": challenge_for("v" * 64)},
        {"platform": "ios", "code_challenge": challenge_for("v" * 64)},
        {"platform": "web", "code_challenge": "short"},
        {"platform": "web", "code_challenge": "+" * 43},
    ],
)
def test_login_rejects_bad_params(browser, google, params):
    assert browser.get("/auth/google/login", params=params).status_code == 422
    assert google.sessions == []


def test_old_google_entrypoints_are_gone(browser, client):
    assert browser.get("/auth/google").status_code == 404
    assert client.post("/auth/google/mobile", json={"id_token": "x"}).status_code == 404
    assert client.post("/auth/google/mobile/exchange", json={"code": "x"}).status_code == 404


@pytest.mark.parametrize("platform", ["web", "mobile"])
def test_callback_redirects_with_code_only(browser, client, google, platform):
    code, verifier = sign_in(browser, google, platform=platform)
    assert len(code) >= 32
    response = exchange(client, code, verifier)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["token_type"] == "bearer"
    me = client.get("/users/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    assert me.json()["email"] == google.user_info["email"]
    assert client.post("/auth/refresh-token", json={"refresh_token": body["refresh_token"]}).status_code == 200


def test_code_is_bound_to_challenge_and_short_lived(browser, db, google):
    verifier = make_verifier()
    google.user_info = user_info()
    start(browser, "web", verifier)
    code = redirect_params(callback(browser), WEB_REDIRECT)["code"]
    row = code_row(db, code)
    assert row.code_challenge == challenge_for(verifier)
    assert row.used_at is None
    assert timedelta(seconds=55) <= row.expires_at - row.created_at <= timedelta(seconds=61)
    assert row.code_hash != code


def test_exchange_with_wrong_verifier_is_400(browser, client, google):
    code, _ = sign_in(browser, google)
    response = exchange(client, code, make_verifier())
    assert response.status_code == 400
    assert response.json()["detail"] == INVALID_CODE


def test_wrong_verifier_burns_code(browser, client, google):
    code, verifier = sign_in(browser, google)
    assert exchange(client, code, make_verifier()).status_code == 400
    assert exchange(client, code, verifier).status_code == 400


def test_second_exchange_of_same_code_is_400(browser, client, google):
    code, verifier = sign_in(browser, google)
    assert exchange(client, code, verifier).status_code == 200
    response = exchange(client, code, verifier)
    assert response.status_code == 400
    assert response.json()["detail"] == INVALID_CODE


def test_expired_code_is_400(browser, client, db, google):
    code, verifier = sign_in(browser, google)
    row = code_row(db, code)
    row.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()
    response = exchange(client, code, verifier)
    assert response.status_code == 400
    assert response.json()["detail"] == INVALID_CODE


@pytest.mark.parametrize("code", ["garbage", "x" * 43])
def test_unknown_code_is_400(client, code):
    assert exchange(client, code, make_verifier()).status_code == 400


@pytest.mark.parametrize("verifier", ["", "short", "x" * 129, "has space" * 6])
def test_malformed_verifier_is_422(client, verifier):
    assert exchange(client, "x" * 43, verifier).status_code == 422


def test_same_google_sub_signs_into_same_account(browser, client, google):
    info = user_info()
    first = exchange(client, *sign_in(browser, google, info)).json()
    renamed = dict(info, email=f"changed{uuid.uuid4().hex[:6]}@example.com")
    second = exchange(client, *sign_in(browser, google, renamed, "mobile")).json()
    me_first = client.get("/users/me", headers={"Authorization": f"Bearer {first['access_token']}"})
    me_second = client.get(
        "/users/me", headers={"Authorization": f"Bearer {second['access_token']}"}
    )
    assert me_first.json()["username"] == me_second.json()["username"]


def test_new_google_user_stores_sub(browser, client, db, google):
    from app.models.users import User

    info = user_info()
    assert exchange(client, *sign_in(browser, google, info)).status_code == 200
    user = db.query(User).filter(User.google_sub == info["sub"]).one()
    assert user.email == info["email"]
    assert user.email_verified is True
    assert user.password_hash is None


def test_existing_password_account_with_same_email_is_409(browser, client, db, google):
    from app.models.users import User

    suffix = uuid.uuid4().hex[:8]
    email = f"pw{suffix}@example.com"
    registered = client.post(
        "/auth/register",
        json={
            "email": email,
            "username": f"pw{suffix}",
            "first_name": "Pw",
            "password": "password123",
        },
    )
    assert registered.status_code == 201
    response = exchange(client, *sign_in(browser, google, user_info(email=email.upper())))
    assert response.status_code == 409
    assert response.json() == {"detail": EMAIL_EXISTS}
    db.expire_all()
    user = db.query(User).filter(User.email == email).one()
    assert user.google_sub is None
    assert user.password_hash is not None


def test_deleted_google_account_can_sign_up_again(browser, client, db, google):
    info = user_info()
    tokens = exchange(client, *sign_in(browser, google, info)).json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert client.request("DELETE", "/users/me", headers=headers).status_code == 204
    again = exchange(client, *sign_in(browser, google, info))
    assert again.status_code == 200, again.text
    me = client.get("/users/me", headers={"Authorization": f"Bearer {again.json()['access_token']}"})
    assert me.json()["email"] == info["email"]


@pytest.mark.parametrize("status_name", ["INACTIVE", "SUSPENDED"])
def test_inactive_google_account_is_403(browser, client, db, google, status_name):
    from app.models.users import AccountStatus, User

    info = user_info()
    exchange(client, *sign_in(browser, google, info))
    user = db.query(User).filter(User.google_sub == info["sub"]).one()
    user.account_status = AccountStatus[status_name]
    db.commit()
    response = exchange(client, *sign_in(browser, google, info))
    assert response.status_code == 403


@pytest.mark.parametrize("platform", ["web", "mobile"])
@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (OAuthError(error="access_denied"), "access_denied"),
        (OAuthError(error="mismatching_state"), "oauth_failed"),
        (RuntimeError("network down"), "oauth_failed"),
    ],
)
def test_callback_oauth_errors_redirect_with_reason(browser, google, platform, error, reason):
    google.error = error
    start(browser, platform)
    target = WEB_REDIRECT if platform == "web" else MOBILE_REDIRECT
    assert redirect_params(callback(browser), target) == {"error": reason}


@pytest.mark.parametrize(
    ("info", "reason"),
    [
        ({"email": None}, "no_email"),
        ({"email": ""}, "no_email"),
        ({"email_verified": False}, "email_not_verified"),
        ({"sub": None}, "oauth_failed"),
    ],
)
def test_callback_bad_userinfo_redirects_with_reason(browser, google, info, reason):
    google.user_info = user_info(**info)
    start(browser, "mobile")
    assert redirect_params(callback(browser), MOBILE_REDIRECT) == {"error": reason}


def test_callback_missing_userinfo_redirects_with_reason(browser, google):
    google.user_info = None
    start(browser, "web")
    assert redirect_params(callback(browser), WEB_REDIRECT) == {"error": "oauth_failed"}


def test_callback_without_login_redirects_web_with_reason(browser, google):
    google.user_info = user_info()
    assert redirect_params(callback(browser), WEB_REDIRECT) == {"error": "session_expired"}


def test_flow_is_consumed_by_callback(browser, google):
    sign_in(browser, google)
    assert redirect_params(callback(browser), WEB_REDIRECT) == {"error": "session_expired"}


def test_tokens_never_in_redirect(browser, google):
    google.user_info = user_info()
    start(browser, "web")
    location = callback(browser).headers["location"]
    assert "token" not in location
    assert "#" not in location


def test_pkce_helper_is_s256():
    from app.core.security import pkce_challenge, pkce_matches

    verifier = make_verifier()
    challenge = pkce_challenge(verifier)
    assert challenge == challenge_for(verifier)
    assert len(challenge) == 43
    assert pkce_matches(verifier, challenge)
    assert not pkce_matches(make_verifier(), challenge)


def test_exchange_assigns_requested_username_for_new_user(browser, client, google):
    desired = f"Claimed_{uuid.uuid4().hex[:8]}"
    code, verifier = sign_in(browser, google, info=user_info())
    response = exchange(client, code, verifier, username=desired)
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    me = client.get("/users/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["username"] == desired.lower()


def test_exchange_does_not_overwrite_existing_user_username(browser, client, google):
    info = user_info()
    first_handle = f"first_{uuid.uuid4().hex[:8]}"
    code1, verifier1 = sign_in(browser, google, info=info)
    first_res = exchange(client, code1, verifier1, username=first_handle)
    assert first_res.status_code == 200

    code2, verifier2 = sign_in(browser, google, info=info)
    second_res = exchange(client, code2, verifier2, username=f"other_{uuid.uuid4().hex[:8]}")
    assert second_res.status_code == 200
    token = second_res.json()["access_token"]
    me = client.get("/users/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json()["username"] == first_handle


def test_exchange_falls_back_when_requested_username_taken(browser, client, google):
    taken = f"taken_{uuid.uuid4().hex[:8]}"
    code1, verifier1 = sign_in(browser, google, info=user_info())
    assert exchange(client, code1, verifier1, username=taken).status_code == 200

    code2, verifier2 = sign_in(browser, google, info=user_info())
    second_res = exchange(client, code2, verifier2, username=taken)
    assert second_res.status_code == 200, second_res.text
    token = second_res.json()["access_token"]
    me = client.get("/users/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json()["username"] != taken


@pytest.mark.parametrize("bad_username", ["ab", "bad name!", "me", "deleted_user"])
def test_exchange_rejects_invalid_requested_username(browser, client, google, bad_username):
    code, verifier = sign_in(browser, google, info=user_info())
    assert exchange(client, code, verifier, username=bad_username).status_code == 422
