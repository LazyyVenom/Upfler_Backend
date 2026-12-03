import uuid
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from authlib.integrations.starlette_client import OAuthError
from fastapi.responses import RedirectResponse
from fastapi.testclient import TestClient

GOOGLE_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth?state=test-state"
APP_REDIRECT = "upfler://auth/callback"
INVALID_CODE = "Invalid or expired code"


class FakeGoogle:
    def __init__(self):
        self.sessions = []
        self.user_info = None
        self.error = None

    async def authorize_redirect(self, request, redirect_uri=None, **kwargs):
        request.session["_state_google_test-state"] = {"data": {"redirect_uri": redirect_uri}}
        self.sessions.append(dict(request.session))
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


def user_info(**overrides):
    suffix = uuid.uuid4().hex[:8]
    info = {
        "email": f"sheet{suffix}@example.com",
        "email_verified": True,
        "given_name": "Sheet",
        "family_name": "User",
    }
    info.update(overrides)
    return info


def start(browser, platform=None):
    params = {"platform": platform} if platform is not None else {}
    return browser.get("/auth/google", params=params)


def callback(browser):
    return browser.get("/auth/google/callback", params={"state": "test-state", "code": "g"})


def app_redirect_params(response):
    assert response.status_code == 302
    location = response.headers["location"]
    assert location.startswith(f"{APP_REDIRECT}?")
    return {key: values[0] for key, values in parse_qs(urlsplit(location).query).items()}


def mobile_code(browser, google, info=None):
    google.user_info = info or user_info()
    start(browser, "mobile")
    params = app_redirect_params(callback(browser))
    assert set(params) == {"code"}
    return params["code"]


def exchange(client, code):
    return client.post("/auth/google/mobile/exchange", json={"code": code})


def set_status(db, email, status):
    from app.models.users import User

    user = db.query(User).filter(User.email == email).one()
    user.account_status = status
    db.commit()


def test_mobile_start_stores_flag_and_redirects_to_google(browser, google):
    response = start(browser, "mobile")
    assert response.status_code == 302
    assert response.headers["location"] == GOOGLE_AUTHORIZE_URL
    assert google.sessions[-1]["google_oauth_platform"] == "mobile"


@pytest.mark.parametrize("platform", [None, "web", "ios", "MOBILE", ""])
def test_non_mobile_start_does_not_store_flag(browser, google, platform):
    response = start(browser, platform)
    assert response.status_code == 302
    assert response.headers["location"] == GOOGLE_AUTHORIZE_URL
    assert "google_oauth_platform" not in google.sessions[-1]


def test_web_start_clears_earlier_mobile_flag(browser, google):
    google.user_info = user_info()
    start(browser, "mobile")
    start(browser)
    assert "google_oauth_platform" not in google.sessions[-1]
    response = callback(browser)
    assert response.status_code == 307
    assert response.headers["location"].startswith("http://localhost:5173/google-callback#")


def test_mobile_callback_redirects_to_app_with_working_code(browser, client, google):
    code = mobile_code(browser, google)
    response = exchange(client, code)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["token_type"] == "bearer"
    me = client.get("/users/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    assert me.json()["email"] == google.user_info["email"]
    refreshed = client.post("/auth/refresh-token", json={"refresh_token": body["refresh_token"]})
    assert refreshed.status_code == 200


def test_mobile_callback_existing_user_gets_same_account(browser, client, google):
    info = user_info()
    first = exchange(client, mobile_code(browser, google, info)).json()
    second = exchange(client, mobile_code(browser, google, info)).json()
    me_first = client.get("/users/me", headers={"Authorization": f"Bearer {first['access_token']}"})
    me_second = client.get(
        "/users/me", headers={"Authorization": f"Bearer {second['access_token']}"}
    )
    assert me_first.json()["username"] == me_second.json()["username"]


def test_mobile_flag_is_consumed_by_callback(browser, google):
    google.user_info = user_info()
    start(browser, "mobile")
    app_redirect_params(callback(browser))
    response = callback(browser)
    assert response.status_code == 307
    assert response.headers["location"].startswith("http://localhost:5173/google-callback#")


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (OAuthError(error="access_denied"), "access_denied"),
        (OAuthError(error="mismatching_state"), "oauth_failed"),
        (OAuthError(), "oauth_failed"),
    ],
)
def test_mobile_callback_oauth_error_redirects_with_error(browser, google, error, reason):
    google.error = error
    start(browser, "mobile")
    assert app_redirect_params(callback(browser)) == {"error": reason}


@pytest.mark.parametrize(
    ("info", "reason"),
    [
        ({"email": None}, "no_email"),
        ({"email": ""}, "no_email"),
        ({"email_verified": False}, "email_not_verified"),
    ],
)
def test_mobile_callback_bad_userinfo_redirects_with_error(browser, google, info, reason):
    google.user_info = user_info(**info)
    start(browser, "mobile")
    assert app_redirect_params(callback(browser)) == {"error": reason}


def test_mobile_callback_unexpected_token_failure_redirects_with_error(browser, google):
    google.error = RuntimeError("network down")
    start(browser, "mobile")
    assert app_redirect_params(callback(browser)) == {"error": "oauth_failed"}


def test_mobile_callback_unexpected_user_failure_redirects_with_error(browser, google, monkeypatch):
    from app.routes.v1 import google_auth

    def boom(db, info):
        raise RuntimeError("db down")

    monkeypatch.setattr(google_auth, "get_or_create_google_user", boom)
    google.user_info = user_info()
    start(browser, "mobile")
    assert app_redirect_params(callback(browser)) == {"error": "oauth_failed"}


def test_mobile_callback_missing_userinfo_redirects_with_error(browser, google):
    google.user_info = None
    start(browser, "mobile")
    assert app_redirect_params(callback(browser)) == {"error": "no_email"}


def test_mobile_callback_inactive_account_redirects_with_error(browser, client, db, google):
    from app.models.users import AccountStatus

    info = user_info()
    mobile_code(browser, google, info)
    set_status(db, info["email"], AccountStatus.SUSPENDED)
    google.user_info = info
    start(browser, "mobile")
    assert app_redirect_params(callback(browser)) == {"error": "account_inactive"}


def test_web_callback_success_unchanged(browser, client, google):
    google.user_info = user_info()
    start(browser)
    response = callback(browser)
    assert response.status_code == 307
    location = response.headers["location"]
    assert location.startswith("http://localhost:5173/google-callback#access_token=")
    fragment = parse_qs(urlsplit(location).fragment)
    assert set(fragment) == {"access_token", "refresh_token"}
    me = client.get("/users/me", headers={"Authorization": f"Bearer {fragment['access_token'][0]}"})
    assert me.status_code == 200


def test_web_callback_without_start_unchanged(browser, google):
    google.user_info = user_info()
    response = callback(browser)
    assert response.status_code == 307
    assert response.headers["location"].startswith("http://localhost:5173/google-callback#")


@pytest.mark.parametrize(
    ("error", "info", "detail"),
    [
        (OAuthError(error="access_denied"), None, "Unable to authorize access token"),
        (None, {"email": None}, "No email found"),
        (None, {"email_verified": False}, "Google account email is not verified"),
    ],
)
def test_web_callback_failures_unchanged(browser, google, error, info, detail):
    google.error = error
    google.user_info = user_info(**(info or {}))
    start(browser)
    response = callback(browser)
    assert response.status_code == 400
    assert response.json()["detail"] == detail


def test_web_callback_inactive_account_unchanged(browser, client, db, google):
    from app.models.users import AccountStatus

    info = user_info()
    mobile_code(browser, google, info)
    set_status(db, info["email"], AccountStatus.INACTIVE)
    google.user_info = info
    start(browser)
    response = callback(browser)
    assert response.status_code == 403
    assert response.json()["detail"] == "Account is not active"


@pytest.mark.parametrize("code", ["garbage", "a.b.c", "x" * 4096])
def test_exchange_rejects_garbage(client, code):
    response = exchange(client, code)
    assert response.status_code == 401
    assert response.json()["detail"] == INVALID_CODE


@pytest.mark.parametrize("code", ["", "x" * 4097])
def test_exchange_rejects_out_of_bounds_body(client, code):
    assert exchange(client, code).status_code == 422


def test_exchange_rejects_expired_code(browser, client, google):
    import jwt

    from app.core.security import GOOGLE_MOBILE_CODE_TYPE, create_token

    claims = jwt.decode(options={"verify_signature": False}, jwt=mobile_code(browser, google))
    expired = create_token(
        {"id": claims["id"], "ver": claims["ver"]}, timedelta(seconds=-1), GOOGLE_MOBILE_CODE_TYPE
    )
    assert jwt.decode(options={"verify_signature": False}, jwt=expired)["type"] == GOOGLE_MOBILE_CODE_TYPE
    response = exchange(client, expired)
    assert response.status_code == 401
    assert response.json()["detail"] == INVALID_CODE


def test_code_expires_after_120_seconds(browser, google):
    import jwt

    claims = jwt.decode(options={"verify_signature": False}, jwt=mobile_code(browser, google))
    assert claims["exp"] - claims["iat"] == 120
    assert claims["type"] == "google_mobile_code"
    assert set(claims) == {"id", "ver", "type", "exp", "iat"}


def test_exchange_rejects_code_signed_with_other_key(browser, client, google):
    import jwt

    claims = jwt.decode(options={"verify_signature": False}, jwt=mobile_code(browser, google))
    forged = jwt.encode(claims, "not-the-secret", algorithm="HS256")
    response = exchange(client, forged)
    assert response.status_code == 401
    assert response.json()["detail"] == INVALID_CODE


def test_exchange_rejects_access_and_refresh_tokens(browser, client, google):
    tokens = exchange(client, mobile_code(browser, google)).json()
    for token in (tokens["access_token"], tokens["refresh_token"]):
        response = exchange(client, token)
        assert response.status_code == 401
        assert response.json()["detail"] == INVALID_CODE


def test_code_is_not_a_bearer_or_refresh_token(browser, client, google):
    code = mobile_code(browser, google)
    me = client.get("/users/me", headers={"Authorization": f"Bearer {code}"})
    assert me.status_code == 401
    refreshed = client.post("/auth/refresh-token", json={"refresh_token": code})
    assert refreshed.status_code == 401
    assert exchange(client, code).status_code == 200


@pytest.mark.parametrize("status_name", ["INACTIVE", "DELETED", "SUSPENDED"])
def test_exchange_rejects_inactive_user(browser, client, db, google, status_name):
    from app.models.users import AccountStatus

    info = user_info()
    code = mobile_code(browser, google, info)
    set_status(db, info["email"], AccountStatus[status_name])
    response = exchange(client, code)
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid or expired code"}


def test_exchange_rejects_code_after_token_version_bump(browser, client, db, google):
    from app.models.users import User

    info = user_info()
    code = mobile_code(browser, google, info)
    user = db.query(User).filter(User.email == info["email"]).one()
    user.token_version = (user.token_version or 0) + 1
    db.commit()
    assert exchange(client, code).status_code == 401
