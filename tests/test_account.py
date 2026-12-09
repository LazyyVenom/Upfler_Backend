import pytest


def me(client, headers):
    return client.get("/users/me", headers=headers).json()


def test_accent_and_theme_persist(client, auth_headers):
    response = client.patch(
        "/users/me", json={"accent_color": "emerald", "theme": "dark"}, headers=auth_headers
    )
    assert response.status_code == 200
    assert me(client, auth_headers)["accent_color"] == "emerald"
    assert me(client, auth_headers)["theme"] == "dark"


def test_unknown_accent_is_422(client, auth_headers):
    assert (
        client.patch("/users/me", json={"accent_color": "neon"}, headers=auth_headers).status_code
        == 422
    )


def test_timezone_validated(client, auth_headers):
    assert (
        client.patch(
            "/users/me", json={"timezone": "Asia/Kolkata"}, headers=auth_headers
        ).status_code
        == 200
    )
    assert me(client, auth_headers)["timezone"] == "Asia/Kolkata"
    assert (
        client.patch("/users/me", json={"timezone": "Mars/Base"}, headers=auth_headers).status_code
        == 422
    )


@pytest.mark.parametrize(
    ("alias", "canonical"),
    [
        ("Asia/Calcutta", "Asia/Kolkata"),
        ("Europe/Kiev", "Europe/Kyiv"),
        ("US/Eastern", "America/New_York"),
    ],
)
def test_timezone_aliases_canonicalized(client, auth_headers, alias, canonical):
    response = client.patch("/users/me", json={"timezone": alias}, headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["timezone"] == canonical
    assert me(client, auth_headers)["timezone"] == canonical


@pytest.mark.parametrize("name", ["posixrules", "localtime", "Factory", "posix/UTC", "right/UTC"])
def test_non_iana_timezone_names_are_422(client, auth_headers, name):
    response = client.patch("/users/me", json={"timezone": name}, headers=auth_headers)
    assert response.status_code == 422
    assert client.get("/xp/me/history", headers=auth_headers).status_code == 200


def test_null_timezone_is_422(client, auth_headers):
    assert (
        client.patch("/users/me", json={"timezone": None}, headers=auth_headers).status_code == 422
    )
    assert me(client, auth_headers)["timezone"] == "UTC"


def test_social_profiles_replace(client, auth_headers):
    first = client.put(
        "/users/me/social-profiles",
        json=[{"platform": "GITHUB", "url": "https://github.com/a"}],
        headers=auth_headers,
    )
    assert first.status_code == 200
    second = client.put(
        "/users/me/social-profiles",
        json=[{"platform": "WEBSITE", "url": "https://a.dev"}],
        headers=auth_headers,
    ).json()
    assert [p["platform"] for p in second] == ["WEBSITE"]


def test_duplicate_platform_is_422(client, auth_headers):
    body = [
        {"platform": "GITHUB", "url": "https://github.com/a"},
        {"platform": "GITHUB", "url": "https://github.com/b"},
    ]
    assert (
        client.put("/users/me/social-profiles", json=body, headers=auth_headers).status_code == 422
    )


def test_change_password(client, auth_headers):
    me_body = me(client, auth_headers)
    wrong = client.post(
        "/users/me/password",
        json={"current_password": "nope", "new_password": "newpassword1"},
        headers=auth_headers,
    )
    assert wrong.status_code == 403
    ok = client.post(
        "/users/me/password",
        json={"current_password": "password123", "new_password": "newpassword1"},
        headers=auth_headers,
    )
    assert ok.status_code == 204
    login = client.post(
        "/auth/login", json={"identifier": me_body["username"], "password": "newpassword1"}
    )
    assert login.status_code == 200


def test_delete_account_blocks_access_and_frees_username(client, auth_headers, db):
    from app.models.users import User

    username = me(client, auth_headers)["username"]
    client.patch("/users/me", json={"country_code": "IN"}, headers=auth_headers)
    row = db.query(User).filter(User.username == username).one()
    user_id = row.id
    deleted = client.request(
        "DELETE", "/users/me", json={"current_password": "password123"}, headers=auth_headers
    )
    assert deleted.status_code == 204
    db.expire_all()
    assert db.get(User, user_id) is None
    assert client.get("/users/me", headers=auth_headers).status_code in (401, 403)
    assert client.get(f"/users/username-available?username={username}").json()["available"] is True


def test_username_available(client, auth_headers):
    taken = me(client, auth_headers)["username"]
    assert client.get(f"/users/username-available?username={taken}").json()["available"] is False


def test_deleted_user_cannot_refresh(client):
    import uuid

    suffix = uuid.uuid4().hex[:8]
    tokens = client.post(
        "/auth/register",
        json={
            "email": f"{suffix}@example.com",
            "username": f"u{suffix}",
            "first_name": "Test",
            "password": "password123",
        },
    ).json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    client.request(
        "DELETE", "/users/me", json={"current_password": "password123"}, headers=headers
    )
    refreshed = client.post("/auth/refresh-token", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 401
