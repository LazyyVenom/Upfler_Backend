import uuid

import pytest
from fastapi.testclient import TestClient

TOO_MANY = {"detail": "Too many requests"}


@pytest.fixture()
def limits(monkeypatch):
    from app.core.rate_limit import limiter

    limiter.reset()
    monkeypatch.setattr(limiter, "enabled", True)
    yield limiter
    limiter.reset()


@pytest.fixture()
def proxied(app):
    return TestClient(app, client=("127.0.0.1", 50000), raise_server_exceptions=False)


def from_ip(ip):
    return {"X-Real-IP": ip}


def bad_login(client, headers=None, identifier=None):
    return client.post(
        "/auth/login",
        json={"identifier": identifier or f"nobody{uuid.uuid4().hex[:6]}", "password": "wrong"},
        headers=headers or {},
    )


def register(client, headers=None):
    suffix = uuid.uuid4().hex[:8]
    return client.post(
        "/auth/register",
        json={
            "email": f"rl{suffix}@example.com",
            "username": f"rl{suffix}",
            "first_name": "Rate",
            "password": "password123",
        },
        headers=headers or {},
    )


def test_eleventh_login_in_a_minute_is_429(proxied, limits):
    headers = from_ip("203.0.113.10")
    for _ in range(10):
        assert bad_login(proxied, headers).status_code == 401
    response = bad_login(proxied, headers)
    assert response.status_code == 429
    assert response.json() == TOO_MANY
    assert 1 <= int(response.headers["retry-after"]) <= 60


def test_different_ips_are_independent(proxied, limits):
    for _ in range(10):
        bad_login(proxied, from_ip("203.0.113.20"))
    assert bad_login(proxied, from_ip("203.0.113.20")).status_code == 429
    assert bad_login(proxied, from_ip("203.0.113.21")).status_code == 401


def test_real_ip_header_ignored_from_non_proxy_peer(app, limits):
    direct = TestClient(app, client=("198.51.100.7", 50000), raise_server_exceptions=False)
    for index in range(10):
        bad_login(direct, from_ip(f"203.0.113.{100 + index}"))
    assert bad_login(direct, from_ip("203.0.113.250")).status_code == 429


def test_login_limited_per_identifier_across_ips(proxied, limits):
    identifier = f"target{uuid.uuid4().hex[:6]}"
    for index in range(20):
        response = bad_login(proxied, from_ip(f"198.18.{index}.1"), identifier)
        assert response.status_code == 401
    response = bad_login(proxied, from_ip("198.18.200.1"), identifier.upper())
    assert response.status_code == 429


def test_register_limited_per_ip(proxied, limits):
    headers = from_ip("203.0.113.30")
    for _ in range(5):
        assert register(proxied, headers).status_code == 201
    assert register(proxied, headers).status_code == 429
    assert register(proxied, from_ip("203.0.113.31")).status_code == 201


def test_refresh_limited_per_ip_and_garbage_is_401_before_limit(proxied, limits):
    headers = from_ip("203.0.113.40")
    for _ in range(30):
        response = proxied.post("/auth/refresh-token", json={"refresh_token": "nope"}, headers=headers)
        assert response.status_code == 401
    response = proxied.post("/auth/refresh-token", json={"refresh_token": "nope"}, headers=headers)
    assert response.status_code == 429
    assert "retry-after" in response.headers


def test_google_login_and_exchange_share_limit(proxied, limits):
    headers = from_ip("203.0.113.50")
    for _ in range(20):
        proxied.post(
            "/auth/google/exchange",
            json={"code": "x" * 43, "code_verifier": "v" * 64},
            headers=headers,
        )
    response = proxied.get(
        "/auth/google/login",
        params={"platform": "web", "code_challenge": "c" * 43},
        headers=headers,
        follow_redirects=False,
    )
    assert response.status_code == 429


def test_password_change_limited_per_user(client, auth_headers, limits):
    for _ in range(5):
        response = client.post(
            "/users/me/password",
            json={"current_password": "wrong", "new_password": "newpassword1"},
            headers=auth_headers,
        )
        assert response.status_code == 403
    response = client.post(
        "/users/me/password",
        json={"current_password": "password123", "new_password": "newpassword1"},
        headers=auth_headers,
    )
    assert response.status_code == 429


def test_email_change_shares_sensitive_limit(client, auth_headers, limits):
    for _ in range(5):
        client.post(
            "/users/me/password",
            json={"current_password": "wrong", "new_password": "newpassword1"},
            headers=auth_headers,
        )
    response = client.patch(
        "/users/me",
        json={"email": f"x{uuid.uuid4().hex[:6]}@example.com", "current_password": "password123"},
        headers=auth_headers,
    )
    assert response.status_code == 429
    assert client.patch("/users/me", json={"bio": "still fine"}, headers=auth_headers).status_code == 200


def test_posts_limited_per_user(client, auth_headers, limits):
    for index in range(20):
        response = client.post("/social/posts", json={"content": f"post {index}"}, headers=auth_headers)
        assert response.status_code == 201, response.text
    response = client.post("/social/posts", json={"content": "one more"}, headers=auth_headers)
    assert response.status_code == 429


def test_follows_limited_per_user(client, auth_headers, limits, monkeypatch):
    from app.core import rate_limit

    monkeypatch.setattr(rate_limit.SOCIAL_TOGGLE, "limit", 3)
    target = register(client).json()
    username = client.get(
        "/users/me", headers={"Authorization": f"Bearer {target['access_token']}"}
    ).json()["username"]
    codes = [
        client.put(f"/users/me/following/{username}", headers=auth_headers).status_code
        for _ in range(4)
    ]
    assert codes[:3] == [200, 200, 200]
    assert codes[3] == 429


def test_limits_are_per_user(client, limits, monkeypatch):
    from app.core import rate_limit

    monkeypatch.setattr(rate_limit.POSTS, "limit", 1)
    first = {"Authorization": f"Bearer {register(client).json()['access_token']}"}
    second = {"Authorization": f"Bearer {register(client).json()['access_token']}"}
    assert client.post("/social/posts", json={"content": "a"}, headers=first).status_code == 201
    assert client.post("/social/posts", json={"content": "b"}, headers=first).status_code == 429
    assert client.post("/social/posts", json={"content": "c"}, headers=second).status_code == 201


def test_window_expires(limits, monkeypatch):
    from app.core import rate_limit

    now = [1000.0]
    monkeypatch.setattr(rate_limit.time, "monotonic", lambda: now[0])
    rule = rate_limit.Rule("unit", 2, 60)
    limits.hit(rule, "k")
    limits.hit(rule, "k")
    with pytest.raises(Exception) as caught:
        limits.hit(rule, "k")
    assert caught.value.status_code == 429
    assert caught.value.headers["Retry-After"] == "60"
    now[0] += 61
    limits.hit(rule, "k")


def test_disabled_limiter_never_blocks(proxied):
    for _ in range(15):
        assert bad_login(proxied, from_ip("203.0.113.60")).status_code == 401
