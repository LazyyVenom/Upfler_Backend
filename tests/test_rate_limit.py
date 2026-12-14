import threading
import uuid

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import text

TOO_MANY = {"detail": "Too many requests"}


@pytest.fixture()
def limits(app, monkeypatch):
    from app.core.rate_limit import limiter

    limiter.reset()
    monkeypatch.setattr(limiter, "enabled", True)
    yield limiter
    limiter.reset()


@pytest.fixture()
def at(app):
    clients = {}

    def client_for(ip):
        if ip not in clients:
            clients[ip] = TestClient(app, client=(ip, 50000), raise_server_exceptions=False)
        return clients[ip]

    return client_for


def bad_login(client, identifier=None):
    return client.post(
        "/auth/login",
        json={"identifier": identifier or f"nobody{uuid.uuid4().hex[:6]}", "password": "wrong"},
    )


def register(client):
    suffix = uuid.uuid4().hex[:8]
    return client.post(
        "/auth/register",
        json={
            "email": f"rl{suffix}@example.com",
            "username": f"rl{suffix}",
            "first_name": "Rate",
            "password": "password123",
        },
    )


def test_eleventh_login_in_a_minute_is_429(at, limits):
    client = at("203.0.113.10")
    for _ in range(10):
        assert bad_login(client).status_code == 401
    response = bad_login(client)
    assert response.status_code == 429
    assert response.json() == TOO_MANY
    assert 1 <= int(response.headers["retry-after"]) <= 60


def test_different_ips_are_independent(at, limits):
    for _ in range(10):
        bad_login(at("203.0.113.20"))
    assert bad_login(at("203.0.113.20")).status_code == 429
    assert bad_login(at("203.0.113.21")).status_code == 401


def test_forwarding_headers_do_not_change_the_key(at, limits):
    client = at("127.0.0.1")
    for index in range(10):
        client.post(
            "/auth/login",
            json={"identifier": f"n{index}", "password": "wrong"},
            headers={"X-Real-IP": f"203.0.113.{100 + index}"},
        )
    assert bad_login(client).status_code == 429


def test_login_limited_per_identifier_and_ip(at, limits, monkeypatch):
    from app.core import rate_limit

    monkeypatch.setattr(rate_limit.LOGIN_IP, "limit", 1000)
    identifier = f"target{uuid.uuid4().hex[:6]}"
    attacker = at("198.18.0.1")
    for _ in range(10):
        assert bad_login(attacker, identifier).status_code == 401
    assert bad_login(attacker, identifier.upper()).status_code == 429
    assert bad_login(attacker).status_code == 401
    assert bad_login(at("198.18.0.2"), identifier).status_code == 401


def test_other_ips_cannot_lock_out_the_owner_below_account_limit(at, limits):
    body = register(at("203.0.113.90")).json()
    username = at("203.0.113.90").get(
        "/users/me", headers={"Authorization": f"Bearer {body['access_token']}"}
    ).json()["username"]
    for index in range(20):
        assert bad_login(at(f"198.18.{index}.9"), username).status_code == 401
    owner = at("203.0.113.91").post(
        "/auth/login", json={"identifier": username, "password": "password123"}
    )
    assert owner.status_code == 200


def test_account_bucket_shared_by_username_and_email(at, limits, monkeypatch):
    from app.core import rate_limit

    monkeypatch.setattr(rate_limit.LOGIN_ACCOUNT, "limit", 4)
    suffix = uuid.uuid4().hex[:8]
    assert register(at("203.0.113.92")).status_code == 201
    created = at("203.0.113.93").post(
        "/auth/register",
        json={
            "email": f"acct{suffix}@example.com",
            "username": f"acct{suffix}",
            "first_name": "Acct",
            "password": "password123",
        },
    )
    assert created.status_code == 201
    for index, identifier in enumerate(
        [f"acct{suffix}", f"ACCT{suffix}@example.com", f"acct{suffix}", f"acct{suffix}@example.com"]
    ):
        assert bad_login(at(f"198.19.{index}.1"), identifier).status_code == 401
    assert bad_login(at("198.19.9.1"), f"acct{suffix}@example.com").status_code == 429
    assert bad_login(at("198.19.9.2"), f"acct{suffix}").status_code == 429


def test_parallel_logins_never_exceed_identifier_limit(at, limits, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    from app.core import rate_limit

    monkeypatch.setattr(rate_limit.LOGIN_IP, "limit", 1000)
    monkeypatch.setattr(rate_limit.LOGIN_IDENTIFIER_IP, "limit", 3)
    identifier = f"race{uuid.uuid4().hex[:6]}"
    client = at("198.18.77.1")
    with ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(lambda _: bad_login(client, identifier).status_code, range(12)))
    assert codes.count(401) == 3
    assert codes.count(429) == 9


def test_register_limited_per_ip(at, limits):
    client = at("203.0.113.30")
    for _ in range(5):
        assert register(client).status_code == 201
    assert register(client).status_code == 429
    assert register(at("203.0.113.31")).status_code == 201


def test_refresh_limited_per_ip_and_garbage_is_401_before_limit(at, limits):
    client = at("203.0.113.40")
    for _ in range(30):
        response = client.post("/auth/refresh-token", json={"refresh_token": "nope"})
        assert response.status_code == 401
    response = client.post("/auth/refresh-token", json={"refresh_token": "nope"})
    assert response.status_code == 429
    assert "retry-after" in response.headers


def test_google_login_and_exchange_share_limit(at, limits):
    client = at("203.0.113.50")
    for _ in range(20):
        client.post("/auth/google/exchange", json={"code": "x" * 43, "code_verifier": "v" * 64})
    response = client.get(
        "/auth/google/login",
        params={"platform": "web", "code_challenge": "c" * 43},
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
    monkeypatch.setattr(rate_limit.time, "time", lambda: now[0])
    rule = rate_limit.Rule("unit", 2, 60)
    limits.hit(rule, "k")
    limits.hit(rule, "k")
    with pytest.raises(Exception) as caught:
        limits.hit(rule, "k")
    assert caught.value.status_code == 429
    assert caught.value.headers["Retry-After"] == "60"
    now[0] += 61
    limits.hit(rule, "k")


def test_disabled_limiter_never_blocks(at):
    for _ in range(15):
        assert bad_login(at("203.0.113.60")).status_code == 401


def stored_hits(rule):
    from app.core.rate_limit import limiter

    with limiter._db().connect() as conn:
        return conn.execute(
            text("SELECT subject, hits FROM rate_limit_hits WHERE rule = :rule"), {"rule": rule}
        ).all()


def test_separate_engines_share_one_limit(limits):
    from app.core import rate_limit

    other = rate_limit.RateLimiter()
    rule = rate_limit.Rule("shared", 3, 60)
    try:
        limits.hit(rule, "k")
        other.hit(rule, "k")
        limits.hit(rule, "k")
        assert other._db() is not limits._db()
        with pytest.raises(HTTPException) as caught:
            other.hit(rule, "k")
        assert caught.value.status_code == 429
        with pytest.raises(HTTPException):
            limits.peek(rule, "k")
    finally:
        other.dispose()


def test_rejected_hits_are_not_recorded(limits, monkeypatch):
    from app.core import rate_limit

    now = [5000.0]
    monkeypatch.setattr(rate_limit.time, "time", lambda: now[0])
    rule = rate_limit.Rule("rejected", 1, 60)
    limits.hit(rule, "k")
    for _ in range(3):
        now[0] += 10
        with pytest.raises(HTTPException) as caught:
            limits.hit(rule, "k")
    assert caught.value.headers["Retry-After"] == "30"
    assert stored_hits("rejected") == [("k", [5000.0])]
    now[0] = 5061
    limits.hit(rule, "k")
    assert stored_hits("rejected") == [("k", [5061.0])]


def test_sliding_window_frees_slots_one_by_one(limits, monkeypatch):
    from app.core import rate_limit

    now = [1000.0]
    monkeypatch.setattr(rate_limit.time, "time", lambda: now[0])
    rule = rate_limit.Rule("sliding", 2, 60)
    limits.hit(rule, "k")
    now[0] = 1030
    limits.hit(rule, "k")
    now[0] = 1059
    with pytest.raises(HTTPException) as caught:
        limits.hit(rule, "k")
    assert caught.value.headers["Retry-After"] == "1"
    now[0] = 1061
    limits.hit(rule, "k")
    with pytest.raises(HTTPException) as caught:
        limits.hit(rule, "k")
    assert caught.value.headers["Retry-After"] == "29"


def test_peek_and_record_share_the_bucket(limits):
    from app.core import rate_limit

    rule = rate_limit.Rule("peek-record", 2, 60)
    limits.peek(rule, "k")
    limits.record(rule, "k")
    limits.record(rule, "k")
    with pytest.raises(HTTPException):
        limits.peek(rule, "k")
    with pytest.raises(HTTPException):
        limits.hit(rule, "k")


def test_concurrent_hits_never_exceed_limit(limits):
    from app.core import rate_limit

    rule = rate_limit.Rule("race", 7, 60)
    workers = [rate_limit.RateLimiter() for _ in range(4)]
    barrier = threading.Barrier(4)
    outcomes = []

    def hammer(worker):
        barrier.wait()
        for _ in range(10):
            try:
                worker.hit(rule, "k")
                outcomes.append(True)
            except HTTPException:
                outcomes.append(False)

    threads = [threading.Thread(target=hammer, args=(worker,)) for worker in workers]
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    finally:
        for worker in workers:
            worker.dispose()
    assert outcomes.count(True) == 7
    assert outcomes.count(False) == 33
    assert len(stored_hits("race")[0][1]) == 7


def test_sweep_removes_expired_buckets(limits, monkeypatch):
    from app.core import rate_limit

    now = [1000.0]
    monkeypatch.setattr(rate_limit.time, "time", lambda: now[0])
    monkeypatch.setattr(rate_limit, "SWEEP_EVERY", 1)
    limits.hit(rate_limit.Rule("short", 5, 10), "old")
    now[0] = 1011
    limits.hit(rate_limit.Rule("long", 5, 60), "new")
    assert stored_hits("short") == []
    assert stored_hits("long") == [("new", [1011.0])]


def test_limiter_never_touches_request_session(limits, db):
    from app.core import rate_limit
    from app.models.users import User

    username = f"s{uuid.uuid4().hex[:8]}"
    db.add(User(username=username, email=f"{username}@example.com", first_name="S"))
    db.flush()
    rule = rate_limit.Rule("session", 1, 60)
    limits.hit(rule, "k")
    with pytest.raises(HTTPException):
        limits.hit(rule, "k")
    assert db.in_transaction()
    assert db.query(User).filter(User.username == username).count() == 1
    db.rollback()
    assert db.query(User).filter(User.username == username).count() == 0
    assert len(stored_hits("session")[0][1]) == 1

def test_sweep_runs_after_the_hit_commits(limits, monkeypatch):
    from sqlalchemy.exc import DBAPIError

    from app.core import rate_limit

    monkeypatch.setattr(rate_limit, "SWEEP_EVERY", 1)
    monkeypatch.setattr(rate_limit, "SWEEP_SQL", text("SELECT 1 / 0"))
    with pytest.raises(DBAPIError):
        limits.hit(rate_limit.Rule("committed", 5, 60), "k")
    assert len(stored_hits("committed")[0][1]) == 1


def test_concurrent_sweeps_do_not_deadlock(limits, monkeypatch):
    from app.core import rate_limit

    monkeypatch.setattr(rate_limit, "SWEEP_EVERY", 1)
    expired = rate_limit.Rule("expired", 100, 1)
    live = rate_limit.Rule("live", 1000, 60)
    workers = [rate_limit.RateLimiter() for _ in range(4)]
    barrier = threading.Barrier(4)
    errors = []

    def churn(worker):
        barrier.wait()
        try:
            for index in range(25):
                worker.record(expired, f"s{index % 5}")
                worker.hit(live, f"s{index % 5}")
        except Exception as error:
            errors.append(error)

    threads = [threading.Thread(target=churn, args=(worker,)) for worker in workers]
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    finally:
        for worker in workers:
            worker.dispose()
    assert errors == []
    assert sum(len(hits) for _, hits in stored_hits("live")) == 100


def test_release_returns_one_slot(limits):
    from app.core import rate_limit

    rule = rate_limit.Rule("release", 2, 60)
    limits.hit(rule, "k")
    limits.hit(rule, "k")
    limits.release(rule, "k")
    limits.hit(rule, "k")
    with pytest.raises(HTTPException):
        limits.hit(rule, "k")
    limits.release(rule, "missing")


@pytest.mark.parametrize(
    "rule_name,method,path,body",
    [
        ("LEARNINGS", "POST", "/learnings", {"title": "Limit me"}),
        (
            "TRACKERS",
            "POST",
            "/progress-trackers",
            {"title": "Fund", "target_value": 10, "unit_label": "x", "unit_position": "prefix"},
        ),
        ("TRACKERS", "POST", "/tracker-units", {"label": "Pages", "value": "pg", "position": "suffix"}),
        (
            "AVATAR_SAVES",
            "PUT",
            "/avatars/me",
            {"loadout": {"hairStyle": "trainer"}, "svg_data": "data:image/svg+xml,<svg/>"},
        ),
    ],
)
def test_creation_endpoints_are_limited_per_user(
    client, auth_headers, limits, monkeypatch, rule_name, method, path, body
):
    from app.core import rate_limit

    monkeypatch.setattr(getattr(rate_limit, rule_name), "limit", 1)
    first = client.request(method, path, json=body, headers=auth_headers)
    assert first.status_code in (200, 201), first.text
    assert client.request(method, path, json=body, headers=auth_headers).status_code == 429


def test_habit_template_creation_is_limited_per_user(
    client, auth_headers, habit_fixtures, limits, monkeypatch
):
    from app.core import rate_limit

    monkeypatch.setattr(rate_limit.HABIT_TEMPLATES, "limit", 1)
    body = {
        "category_id": str(habit_fixtures["category"].id),
        "name": "Limited",
        "icon_id": str(habit_fixtures["icon"].id),
        "habit_type": "POSITIVE",
        "unit_id": str(habit_fixtures["unit"].id),
    }
    assert client.post("/habits/templates", json=body, headers=auth_headers).status_code == 201
    assert client.post("/habits/templates", json=body, headers=auth_headers).status_code == 429
