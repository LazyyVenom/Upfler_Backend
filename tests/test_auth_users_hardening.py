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


def test_register_lowercases_email_and_blocks_case_duplicates(client):
    suffix = _suffix()
    first, _ = register(client, email=f"Mixed{suffix}@Example.com")
    assert first.status_code == 201
    me = client.get("/users/me", headers=headers_for(first)).json()
    assert me["email"] == f"mixed{suffix}@example.com"
    second, _ = register(client, email=f"MIXED{suffix}@example.com")
    assert second.status_code == 409


def test_login_identifier_is_case_insensitive(client):
    response, body = register(client)
    for identifier in (body["username"].upper(), body["email"].upper(), f"  {body['username']} "):
        login = client.post(
            "/auth/login", json={"identifier": identifier, "password": body["password"]}
        )
        assert login.status_code == 200, identifier


def test_patch_email_lowercased_and_conflict(client):
    a, _ = register(client)
    b, b_body = register(client)
    clash = client.patch(
        "/users/me", json={"email": b_body["email"].upper()}, headers=headers_for(a)
    )
    assert clash.status_code == 409
    new_email = f"New{_suffix()}@Example.com"
    ok = client.patch("/users/me", json={"email": new_email}, headers=headers_for(a))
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


def test_password_change_revokes_old_tokens(client):
    a, body = register(client)
    old_access = headers_for(a)
    old_refresh = a.json()["refresh_token"]
    change = client.post(
        "/users/me/password",
        json={"current_password": body["password"], "new_password": "brandnewpass1"},
        headers=old_access,
    )
    assert change.status_code == 200
    new_tokens = change.json()
    assert set(new_tokens) == {"access_token", "refresh_token", "token_type"}
    assert new_tokens["token_type"] == "bearer"
    new_headers = {"Authorization": f"Bearer {new_tokens['access_token']}"}
    assert client.get("/users/me", headers=new_headers).status_code == 200
    assert (
        client.post(
            "/auth/refresh-token", json={"refresh_token": new_tokens["refresh_token"]}
        ).status_code
        == 200
    )
    assert client.get("/users/me", headers=old_access).status_code == 401
    assert (
        client.post("/auth/refresh-token", json={"refresh_token": old_refresh}).status_code == 401
    )
    login = client.post(
        "/auth/login", json={"identifier": body["username"], "password": "brandnewpass1"}
    )
    assert login.status_code == 200
    assert client.get("/users/me", headers=headers_for(login)).status_code == 200


def test_delete_account_not_blocked_by_username_squatter(client, db):
    from app.models.users import User

    victim, victim_body = register(client)
    squatter, squatter_body = register(client)
    victim_user = db.query(User).filter(User.username == victim_body["username"]).one()
    squatter_user = db.query(User).filter(User.username == squatter_body["username"]).one()
    squatter_user.username = f"deleted_{victim_user.id.hex[:12]}"
    db.commit()
    response = client.request(
        "DELETE",
        "/users/me",
        json={"password": victim_body["password"]},
        headers=headers_for(victim),
    )
    assert response.status_code == 204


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


def test_google_login_links_existing_password_account(db, client):
    from app.models.users import User
    from app.services.auth import get_or_create_google_user

    _, body = register(client)
    user = get_or_create_google_user(
        db, {"email": body["email"].upper(), "given_name": "G", "family_name": "U"}
    )
    assert user.username == body["username"]
    assert user.email_verified is True
    assert db.query(User).filter(User.email == body["email"]).count() == 1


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


def test_bearer_scheme_in_openapi(client):
    schemes = client.get("/openapi.json").json()["components"]["securitySchemes"]
    assert any(s.get("scheme") == "bearer" for s in schemes.values())


def test_google_link_unverified_account_clears_password(db, client):
    from app.models.users import User
    from app.services.auth import get_or_create_google_user

    _, body = register(client)
    user = db.query(User).filter(User.username == body["username"]).one()
    user.password_reset_token = "reset"
    user.email_verification_token = "verify"
    db.commit()
    linked = get_or_create_google_user(db, {"email": body["email"], "given_name": "G"})
    db.refresh(linked)
    assert linked.id == user.id
    assert linked.email_verified is True
    assert linked.password_hash is None
    assert linked.password_reset_token is None
    assert linked.email_verification_token is None
    login = client.post(
        "/auth/login", json={"identifier": body["username"], "password": body["password"]}
    )
    assert login.status_code == 401


def test_google_link_verified_account_keeps_password(db, client):
    from app.models.users import User
    from app.services.auth import get_or_create_google_user

    _, body = register(client)
    user = db.query(User).filter(User.username == body["username"]).one()
    user.email_verified = True
    db.commit()
    linked = get_or_create_google_user(db, {"email": body["email"], "given_name": "G"})
    db.refresh(linked)
    assert linked.password_hash is not None
    login = client.post(
        "/auth/login", json={"identifier": body["username"], "password": body["password"]}
    )
    assert login.status_code == 200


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
