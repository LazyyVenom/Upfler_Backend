import uuid

import pytest


def _suffix():
    return uuid.uuid4().hex[:8]


def register(client, **overrides):
    suffix = _suffix()
    body = {
        "email": f"{suffix}@example.com",
        "username": f"u{suffix}",
        "first_name": "Test",
        "last_name": "",
        "password": "password123",
    }
    body.update(overrides)
    return client.post("/auth/register", json=body), body


def headers_for(response):
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_register_lowercases_email(client):
    suffix = _suffix()
    first, _ = register(client, email=f"Mixed{suffix}@Example.com")
    assert first.status_code == 201
    me = client.get("/users/me", headers=headers_for(first)).json()
    assert me["email"] == f"mixed{suffix}@example.com"


def _verify(db, email):
    from app.models.users import User

    db.query(User).filter(User.email == email.lower()).update({User.email_verified: True})
    db.commit()


def test_register_blocked_only_by_verified_email(client, db):
    suffix = _suffix()
    first, _ = register(client, email=f"dup{suffix}@example.com")
    assert first.status_code == 201
    second, _ = register(client, email=f"DUP{suffix}@example.com")
    assert second.status_code == 201
    other = f"held{suffix}@example.com"
    assert register(client, email=other)[0].status_code == 201
    _verify(db, other)
    assert register(client, email=other.upper())[0].status_code == 409


def test_ambiguous_unverified_email_cannot_log_in_but_username_can(client):
    email = f"amb{_suffix()}@example.com"
    _, owner = register(client, email=email)
    register(client, email=email, password="squatter123")
    by_email = client.post("/auth/login", json={"identifier": email, "password": "password123"})
    assert by_email.status_code == 401
    by_name = client.post(
        "/auth/login", json={"identifier": owner["username"], "password": "password123"}
    )
    assert by_name.status_code == 200


def test_verified_email_wins_login_lookup(client, db):
    email = f"win{_suffix()}@example.com"
    from app.core.security import hash_password
    from app.models.users import User

    register(client, email=email, password="squatter123")
    owner = User(
        first_name="Owner",
        username=f"o{_suffix()}",
        email=email,
        email_verified=True,
        password_hash=hash_password("ownerpass1"),
    )
    db.add(owner)
    db.commit()
    assert (
        client.post("/auth/login", json={"identifier": email, "password": "ownerpass1"}).status_code
        == 200
    )
    assert (
        client.post("/auth/login", json={"identifier": email, "password": "squatter123"}).status_code
        == 401
    )


def test_login_identifier_is_case_insensitive(client):
    response, body = register(client)
    for identifier in (body["username"].upper(), body["email"].upper(), f"  {body['username']} "):
        login = client.post(
            "/auth/login", json={"identifier": identifier, "password": body["password"]}
        )
        assert login.status_code == 200, identifier


def test_patch_email_lowercased_and_conflict(client, db):
    a, _ = register(client)
    b, b_body = register(client)
    unverified = client.patch(
        "/users/me",
        json={"email": b_body["email"].upper(), "current_password": "password123"},
        headers=headers_for(a),
    )
    assert unverified.status_code == 200
    c, c_body = register(client)
    _verify(db, c_body["email"])
    clash = client.patch(
        "/users/me",
        json={"email": c_body["email"].upper(), "current_password": "password123"},
        headers=headers_for(a),
    )
    assert clash.status_code == 409
    new_email = f"New{_suffix()}@Example.com"
    ok = client.patch(
        "/users/me",
        json={"email": new_email, "current_password": "password123"},
        headers=headers_for(a),
    )
    assert ok.status_code == 200
    assert ok.json()["email"] == new_email.lower()


def test_patch_null_email_is_422(client):
    a, _ = register(client)
    assert (
        client.patch("/users/me", json={"email": None}, headers=headers_for(a)).status_code == 422
    )


def test_reserved_email_domain_does_not_break_me(client, db):
    from app.models.users import User

    response, body = register(client)
    user = db.query(User).filter(User.username == body["username"]).one()
    user.email = f"demo{_suffix()}@upfler.local"
    db.commit()
    me = client.get("/users/me", headers=headers_for(response))
    assert me.status_code == 200
    assert me.json()["email"] == user.email


@pytest.mark.parametrize("username", ["me", "Suggested", "profile", "interests", "deleted_abc123"])
def test_reserved_usernames_rejected(client, username):
    response, _ = register(client, username=username)
    assert response.status_code == 422
    a, _ = register(client)
    patch = client.patch("/users/me", json={"username": username}, headers=headers_for(a))
    assert patch.status_code == 422


def test_username_available_normalizes(client):
    _, body = register(client)
    taken = client.get("/users/username-available", params={"username": body["username"].upper()})
    assert taken.status_code == 200
    assert taken.json() == {"available": False}
    assert (
        client.get("/users/username-available", params={"username": "Bad Name!"}).status_code == 422
    )
    assert client.get("/users/username-available", params={"username": "me"}).status_code == 422


def test_password_over_72_bytes_rejected(client):
    response, _ = register(client, password="é" * 40)
    assert response.status_code == 422
    a, body = register(client)
    change = client.post(
        "/users/me/password",
        json={"current_password": body["password"], "new_password": "x" * 200},
        headers=headers_for(a),
    )
    assert change.status_code == 422


def test_password_change_revokes_other_sessions(client):
    a, body = register(client)
    other = client.post(
        "/auth/login", json={"identifier": body["username"], "password": body["password"]}
    )
    change = client.post(
        "/users/me/password",
        json={"current_password": body["password"], "new_password": "brandnewpass1"},
        headers=headers_for(a),
    )
    assert change.status_code == 204
    assert client.get("/users/me", headers=headers_for(a)).status_code == 200
    assert client.get("/users/me", headers=headers_for(other)).status_code == 401
    assert (
        client.post(
            "/auth/refresh-token", json={"refresh_token": other.json()["refresh_token"]}
        ).status_code
        == 401
    )
    login = client.post(
        "/auth/login", json={"identifier": body["username"], "password": "brandnewpass1"}
    )
    assert login.status_code == 200


def test_update_username_race_maps_to_409(client, monkeypatch):
    import app.services.users as users_service

    a, _ = register(client)
    _, b_body = register(client)
    monkeypatch.setattr(users_service, "username_exists", lambda db, username: False)
    response = client.patch(
        "/users/me", json={"username": b_body["username"]}, headers=headers_for(a)
    )
    assert response.status_code == 409


def test_interest_duplicate_is_409_without_precheck(client, habit_fixtures):
    a, _ = register(client)
    category_id = str(habit_fixtures["category"].id)
    assert client.post(f"/users/interests/{category_id}", headers=headers_for(a)).status_code == 201
    assert client.post(f"/users/interests/{category_id}", headers=headers_for(a)).status_code == 409


def test_follow_lists_hide_suspended_and_trim_names(client, db):
    from app.models.users import AccountStatus, User

    target, target_body = register(client)
    follower, follower_body = register(client, last_name="")
    suspended, suspended_body = register(client)
    for resp in (follower, suspended):
        assert (
            client.put(
                f"/users/me/following/{target_body['username']}", headers=headers_for(resp)
            ).status_code
            == 200
        )
    user = db.query(User).filter(User.username == suspended_body["username"]).one()
    user.account_status = AccountStatus.SUSPENDED
    db.commit()
    items = client.get(
        f"/users/{target_body['username']}/followers", headers=headers_for(target)
    ).json()["items"]
    assert [i["username"] for i in items] == [follower_body["username"]]
    assert items[0]["name"] == "Test"


def test_suggested_hides_deleted_users(client, db):
    from datetime import UTC, datetime

    from app.models.users import User

    a, _ = register(client)
    _, ghost_body = register(client)
    ghost = db.query(User).filter(User.username == ghost_body["username"]).one()
    ghost.deleted_at = datetime.now(UTC)
    db.commit()
    names = []
    page = 1
    while True:
        data = client.get(
            "/users/suggested", params={"page": page, "size": 100}, headers=headers_for(a)
        ).json()
        names += [i["username"] for i in data["items"]]
        if page * 100 >= data["total"]:
            break
        page += 1
    assert ghost_body["username"] not in names


def test_profile_shows_public_goals_beyond_private_ones(client, db, monkeypatch):
    import app.services.profile as profile_service

    owner, owner_body = register(client)
    viewer, _ = register(client)
    monkeypatch.setattr(profile_service, "PROFILE_COLLECTION_LIMIT", 2)
    for publishing_type in ("PRIVATE", "PRIVATE", "PUBLIC"):
        created = client.post(
            "/goals",
            json={"title": f"goal {publishing_type}", "publishing_type": publishing_type},
            headers=headers_for(owner),
        )
        assert created.status_code in (200, 201), created.text
    profile = client.get(f"/users/profile/{owner_body['username']}", headers=headers_for(viewer))
    assert profile.status_code == 200
    assert len(profile.json()["goals"]["PUBLIC"]) == 1


def test_huge_page_is_422(client):
    a, a_body = register(client)
    url = f"/users/{a_body['username']}/followers"
    response = client.get(url, params={"page": "99999999999999999999"}, headers=headers_for(a))
    assert response.status_code == 422
    superscript = client.get(url, params={"page": "\u00b2"}, headers=headers_for(a))
    assert superscript.status_code == 422


def test_nul_bytes_are_422(client):
    a, _ = register(client)
    assert (
        client.post("/auth/login", json={"identifier": "a\x00b", "password": "x"}).status_code
        == 422
    )
    assert (
        client.patch("/users/me", json={"bio": "hi\x00"}, headers=headers_for(a)).status_code == 422
    )
    assert client.get("/users/profile/a%00b", headers=headers_for(a)).status_code == 422
    assert (
        client.get("/users", params={"query": "a\x00"}, headers=headers_for(a)).status_code == 422
    )


def test_nan_in_validation_error_is_422(client):
    response = client.post(
        "/auth/register",
        content=b'{"email": NaN, "username": Infinity, "first_name": "x", "password": "password123"}',
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422


def test_500_carries_cors_headers(app):
    from fastapi.testclient import TestClient

    from app.configs.config import settings

    @app.get("/__boom_for_test")
    def boom():
        raise RuntimeError("boom")

    try:
        origin = settings.CORS_ORIGINS[0]
        response = TestClient(app, raise_server_exceptions=False).get(
            "/__boom_for_test", headers={"Origin": origin}
        )
        assert response.status_code == 500
        assert response.headers.get("access-control-allow-origin") == origin
    finally:
        app.router.routes = [
            r for r in app.router.routes if getattr(r, "path", "") != "/__boom_for_test"
        ]


def test_preflight_is_cacheable_for_a_day(client):
    from app.configs.config import settings

    response = client.options(
        "/users/me",
        headers={
            "Origin": settings.CORS_ORIGINS[0],
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-max-age"] == "86400"


def test_bearer_scheme_in_openapi(client):
    schemes = client.get("/openapi.json").json()["components"]["securitySchemes"]
    assert any(s.get("scheme") == "bearer" for s in schemes.values())


@pytest.mark.parametrize("code", ["12", "zz", "in", "I1", "IND"])
def test_invalid_country_code_is_422(client, code):
    a, _ = register(client)
    response = client.patch("/users/me", json={"country_code": code}, headers=headers_for(a))
    assert response.status_code == 422


def test_valid_country_code_and_null(client):
    a, _ = register(client)
    ok = client.patch("/users/me", json={"country_code": "IN"}, headers=headers_for(a))
    assert ok.status_code == 200
    assert ok.json()["country_code"] == "IN"
    cleared = client.patch("/users/me", json={"country_code": None}, headers=headers_for(a))
    assert cleared.status_code == 200
    assert cleared.json()["country_code"] is None


def test_search_reports_follow_state_and_excludes_self(client):
    prefix = f"s{_suffix()}"
    viewer, viewer_body = register(client, username=f"{prefix}a")
    register(client, username=f"{prefix}b")
    register(client, username=f"{prefix}c")
    headers = headers_for(viewer)
    assert client.put(f"/users/me/following/{prefix}b", headers=headers).status_code in (200, 204)

    items = client.get("/users", params={"query": prefix}, headers=headers).json()["items"]
    states = {item["username"]: item["is_following"] for item in items}
    assert states == {f"{prefix}b": True, f"{prefix}c": False}
    assert viewer_body["username"] not in states
