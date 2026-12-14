import base64
import hashlib
import json
import secrets
import time
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from authlib.integrations.starlette_client import OAuthError
from fastapi.testclient import TestClient
from itsdangerous import TimestampSigner
from joserfc import jwt
from joserfc.jwk import RSAKey

GOOGLE_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_ISSUER = "https://accounts.google.com"
WEB_REDIRECT = "https://upfler.com/google-callback"
MOBILE_REDIRECT = "upfler://auth"
INVALID_CODE = "Invalid or expired code"
EMAIL_EXISTS = "An account with this email exists. Log in with your password."
SIGNING_KEY = RSAKey.generate_key(2048, parameters={"kid": "test-key"}, private=True)


class FakeTokenEndpoint:
    def __init__(self, client_id):
        self.client_id = client_id
        self.user_info = None
        self.error = None
        self.nonce_override = None
        self.nonces = {}
        self.requests = []

    def id_token(self, nonce):
        now = int(time.time())
        claims = {
            "iss": GOOGLE_ISSUER,
            "aud": self.client_id,
            "iat": now,
            "exp": now + 300,
            "nonce": self.nonce_override or nonce,
        }
        claims.update({k: v for k, v in (self.user_info or {}).items() if v is not None})
        return jwt.encode({"alg": "RS256", "kid": "test-key"}, claims, SIGNING_KEY)

    async def fetch_access_token(self, redirect_uri=None, **kwargs):
        self.requests.append({"redirect_uri": redirect_uri, **kwargs})
        if self.error is not None:
            raise self.error
        token = {"access_token": "google-access", "token_type": "Bearer"}
        if self.user_info is not None:
            token["id_token"] = self.id_token(self.nonces.get(kwargs.get("code")))
        return token


@pytest.fixture()
def google(monkeypatch):
    from app.routes.v1 import google_auth

    client = google_auth.oauth.google
    fake = FakeTokenEndpoint(client.client_id)
    metadata = {
        "issuer": GOOGLE_ISSUER,
        "authorization_endpoint": GOOGLE_AUTHORIZE_URL,
        "token_endpoint": "https://oauth2.googleapis.com/token",
        "id_token_signing_alg_values_supported": ["RS256"],
        "jwks": {"keys": [SIGNING_KEY.as_dict(private=False)]},
        "_loaded_at": time.time(),
    }
    monkeypatch.setattr(client, "server_metadata", metadata)
    monkeypatch.setattr(client, "fetch_access_token", fake.fetch_access_token)
    return fake


@pytest.fixture()
def browser(app):
    client = TestClient(
        app,
        base_url="https://testserver",
        follow_redirects=False,
        raise_server_exceptions=False,
    )
    client.nonces = {}
    return client


def session_of(browser):
    from app.configs.config import settings

    raw = browser.cookies.get("session")
    if not raw:
        return {}
    signer = TimestampSigner(settings.SESSION_SECRET_KEY.get_secret_value())
    return json.loads(base64.b64decode(signer.unsign(raw)))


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
    response = browser.get("/auth/google/login", params=params)
    if response.status_code == 302:
        query = parse_qs(urlsplit(response.headers["location"]).query)
        browser.last_state = query["state"][0]
        browser.nonces[browser.last_state] = query["nonce"][0]
    return response


def callback(browser, state=None, google=None, **params):
    state = state or getattr(browser, "last_state", "unknown-state")
    code = f"g-{state}"
    if google is not None and state in browser.nonces:
        google.nonces[code] = browser.nonces[state]
    query = {"state": state, "code": code, **params}
    return browser.get(
        "/auth/google/callback", params={k: v for k, v in query.items() if v is not None}
    )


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
    params = redirect_params(callback(browser, google=google), target)
    assert params == {"code": params["code"], "flow": challenge_for(verifier)}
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
    location = urlsplit(response.headers["location"])
    assert f"{location.scheme}://{location.netloc}{location.path}" == GOOGLE_AUTHORIZE_URL
    query = {key: values[0] for key, values in parse_qs(location.query).items()}
    assert query["redirect_uri"] == "http://localhost:8000/auth/google/callback"
    assert query["response_type"] == "code"
    assert query["state"] == browser.last_state
    flows = session_of(browser)["google_oauth_flows"]
    flow = flows[browser.last_state]
    assert list(flows) == [browser.last_state]
    assert flow["platform"] == platform
    assert flow["code_challenge"] == challenge_for(verifier)
    assert flow["nonce"] == query["nonce"]
    assert flow["exp"] > time.time()
    assert not any(key.startswith("_state_google_") for key in session_of(browser))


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
    assert session_of(browser) == {}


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
    assert (
        client.post(
            "/auth/refresh-token", json={"refresh_token": body["refresh_token"]}
        ).status_code
        == 200
    )


def test_code_is_bound_to_challenge_and_short_lived(browser, db, google):
    verifier = make_verifier()
    google.user_info = user_info()
    start(browser, "web", verifier)
    code = redirect_params(callback(browser, google=google), WEB_REDIRECT)["code"]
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


def test_unverified_password_account_releases_email_to_google(browser, client, db, google):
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
    info = user_info(email=email.upper())
    response = exchange(client, *sign_in(browser, google, info))
    assert response.status_code == 200, response.text
    db.expire_all()
    owner = db.query(User).filter(User.email == email).one()
    assert owner.google_sub == info["sub"]
    assert owner.email_verified is True
    password_account = db.query(User).filter(User.username == f"pw{suffix}").one()
    assert password_account.email is None
    assert password_account.google_sub is None
    login = client.post(
        "/auth/login", json={"identifier": f"pw{suffix}", "password": "password123"}
    )
    assert login.status_code == 200
    me = client.get(
        "/users/me", headers={"Authorization": f"Bearer {login.json()['access_token']}"}
    )
    assert me.status_code == 200
    assert me.json()["email"] == ""


def test_verified_account_with_same_email_is_409(browser, client, db, google):
    from app.models.users import User

    email = f"ver{uuid.uuid4().hex[:8]}@example.com"
    db.add(User(first_name="V", username=f"v{uuid.uuid4().hex[:8]}", email=email, email_verified=True))
    db.commit()
    response = exchange(client, *sign_in(browser, google, user_info(email=email)))
    assert response.status_code == 409
    assert response.json() == {"detail": EMAIL_EXISTS}


def test_deleted_google_account_can_sign_up_again(browser, client, db, google):
    info = user_info()
    tokens = exchange(client, *sign_in(browser, google, info)).json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert client.request("DELETE", "/users/me", headers=headers).status_code == 204
    again = exchange(client, *sign_in(browser, google, info))
    assert again.status_code == 200, again.text
    me = client.get(
        "/users/me", headers={"Authorization": f"Bearer {again.json()['access_token']}"}
    )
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
        (OAuthError(error="invalid_grant"), "oauth_failed"),
        (OAuthError(error="access_denied"), "access_denied"),
        (RuntimeError("network down"), "oauth_failed"),
    ],
)
def test_callback_token_errors_redirect_with_reason(browser, google, platform, error, reason):
    google.user_info = user_info()
    google.error = error
    verifier = make_verifier()
    start(browser, platform, verifier)
    target = WEB_REDIRECT if platform == "web" else MOBILE_REDIRECT
    assert redirect_params(callback(browser, google=google), target) == {
        "error": reason,
        "flow": challenge_for(verifier),
    }


@pytest.mark.parametrize("platform", ["web", "mobile"])
@pytest.mark.parametrize(
    ("error", "reason"),
    [("access_denied", "access_denied"), ("server_error", "oauth_failed")],
)
def test_callback_google_error_param_redirects_with_reason(
    browser, google, platform, error, reason
):
    verifier = make_verifier()
    start(browser, platform, verifier)
    target = WEB_REDIRECT if platform == "web" else MOBILE_REDIRECT
    response = callback(browser, google=google, code=None, error=error)
    assert redirect_params(response, target) == {"error": reason, "flow": challenge_for(verifier)}
    assert google.requests == []


def test_callback_without_code_redirects_with_reason(browser, google):
    verifier = make_verifier()
    start(browser, "web", verifier)
    response = callback(browser, google=google, code=None)
    assert redirect_params(response, WEB_REDIRECT) == {
        "error": "oauth_failed",
        "flow": challenge_for(verifier),
    }


def test_callback_rejects_id_token_with_wrong_nonce(browser, google):
    google.user_info = user_info()
    google.nonce_override = "not-the-flow-nonce"
    verifier = make_verifier()
    start(browser, "web", verifier)
    assert redirect_params(callback(browser, google=google), WEB_REDIRECT) == {
        "error": "oauth_failed",
        "flow": challenge_for(verifier),
    }


def test_callback_sends_code_and_redirect_uri_to_token_endpoint(browser, google):
    google.user_info = user_info()
    start(browser, "web")
    state = browser.last_state
    callback(browser, google=google)
    assert google.requests == [
        {"redirect_uri": "http://localhost:8000/auth/google/callback", "code": f"g-{state}"}
    ]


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
    verifier = make_verifier()
    start(browser, "mobile", verifier)
    assert redirect_params(callback(browser, google=google), MOBILE_REDIRECT) == {
        "error": reason,
        "flow": challenge_for(verifier),
    }


def test_callback_missing_userinfo_redirects_with_reason(browser, google):
    google.user_info = None
    verifier = make_verifier()
    start(browser, "web", verifier)
    assert redirect_params(callback(browser, google=google), WEB_REDIRECT) == {
        "error": "oauth_failed",
        "flow": challenge_for(verifier),
    }


def test_callback_without_login_redirects_web_with_reason(browser, google):
    google.user_info = user_info()
    assert redirect_params(callback(browser, google=google), WEB_REDIRECT) == {
        "error": "session_expired"
    }


def test_flow_is_consumed_by_callback(browser, google):
    sign_in(browser, google)
    assert redirect_params(callback(browser, google=google), WEB_REDIRECT) == {
        "error": "session_expired"
    }


def test_callback_with_unknown_state_redirects_with_reason(browser, google):
    google.user_info = user_info()
    start(browser, "web")
    assert redirect_params(callback(browser, "other-state", google), WEB_REDIRECT) == {
        "error": "session_expired"
    }


def test_callback_without_state_keeps_pending_flows(browser, google):
    start(browser, "web")
    state = browser.last_state
    response = browser.get("/auth/google/callback", params={"code": "g"})
    assert redirect_params(response, WEB_REDIRECT) == {"error": "session_expired"}
    assert list(session_of(browser)["google_oauth_flows"]) == [state]
    google.user_info = user_info()
    assert "code" in redirect_params(callback(browser, state, google), WEB_REDIRECT)


def test_unknown_state_keeps_other_pending_flows(browser, google):
    start(browser, "web")
    state = browser.last_state
    callback(browser, "other-state", google)
    google.user_info = user_info()
    assert "code" in redirect_params(callback(browser, state, google), WEB_REDIRECT)


def test_expired_flow_redirects_with_reason(browser, google, monkeypatch):
    from app.routes.v1 import google_auth

    start(browser, "web")
    real_time = time.time
    monkeypatch.setattr(
        google_auth.time, "time", lambda: real_time() + google_auth.FLOW_TTL_SECONDS + 1
    )
    google.user_info = user_info()
    assert redirect_params(callback(browser, google=google), WEB_REDIRECT) == {
        "error": "session_expired"
    }
    assert google.requests == []


def test_expired_flows_are_pruned_on_next_login(browser, google, monkeypatch):
    from app.routes.v1 import google_auth

    start(browser, "web")
    old_state = browser.last_state
    real_time = time.time
    monkeypatch.setattr(
        google_auth.time, "time", lambda: real_time() + google_auth.FLOW_TTL_SECONDS + 1
    )
    start(browser, "web")
    assert list(session_of(browser)["google_oauth_flows"]) == [browser.last_state]
    assert old_state != browser.last_state


def test_session_cookie_stays_small_with_max_flows(browser, google):
    from app.routes.v1.google_auth import MAX_PENDING_FLOWS

    for _ in range(MAX_PENDING_FLOWS + 3):
        start(browser, "web")
    assert len(browser.cookies.get("session")) < 1800


@pytest.mark.parametrize("finish_first_started_first", [True, False])
def test_parallel_logins_each_redeem_their_own_code(
    browser, client, google, finish_first_started_first
):
    verifiers = [make_verifier(), make_verifier()]
    states = []
    for verifier in verifiers:
        start(browser, "web", verifier)
        states.append(browser.last_state)
    assert states[0] != states[1]

    order = [0, 1] if finish_first_started_first else [1, 0]
    for index in order:
        google.user_info = user_info()
        params = redirect_params(callback(browser, states[index], google), WEB_REDIRECT)
        assert params["flow"] == challenge_for(verifiers[index])
        response = exchange(client, params["code"], verifiers[index])
        assert response.status_code == 200, response.text
    assert "google_oauth_flows" not in session_of(browser)


def test_pending_flows_are_capped(browser, google):
    from app.routes.v1.google_auth import FLOWS_SESSION_KEY, MAX_PENDING_FLOWS

    states = []
    for _ in range(MAX_PENDING_FLOWS + 2):
        start(browser, "web")
        states.append(browser.last_state)
    assert list(session_of(browser)[FLOWS_SESSION_KEY]) == states[-MAX_PENDING_FLOWS:]
    google.user_info = user_info()
    assert "code" in redirect_params(callback(browser, states[2], google), WEB_REDIRECT)
    google.user_info = user_info()
    assert redirect_params(callback(browser, states[0], google), WEB_REDIRECT) == {
        "error": "session_expired"
    }


def test_tokens_never_in_redirect(browser, google):
    google.user_info = user_info()
    start(browser, "web")
    location = callback(browser, google=google).headers["location"]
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
