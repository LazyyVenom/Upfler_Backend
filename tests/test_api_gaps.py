import pytest
import uuid

from _clock import utc_today


def register(client):
    suffix = uuid.uuid4().hex[:8]
    response = client.post(
        "/auth/register",
        json={
            "email": f"{suffix}@example.com",
            "username": f"u{suffix}",
            "first_name": "Other",
            "last_name": "User",
            "password": "password123",
        },
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def log_habit(client, headers, habit):
    response = client.post(
        "/habits/logs",
        json={
            "template_id": habit,
            "value": 1.0,
            "mode": "SET",
            "date": utc_today().isoformat(),
        },
        headers=headers,
    )
    assert response.status_code == 200, response.text
    return response.json()["id"]


def post_with_log(client, headers, log_id):
    return client.post(
        "/social/posts",
        json={
            "content": "hello",
            "attachments": [{"attachment_type": "HABIT_LOG", "habit_log_id": log_id}],
        },
        headers=headers,
    )


def test_create_learning_returns_rewards(client, auth_headers):
    response = client.post("/learnings", json={"title": "t", "takeaway": "k"}, headers=auth_headers)
    assert response.status_code == 201
    assert response.json()["rewards"]["xp"] == 40


def test_list_learnings_has_no_rewards(client, auth_headers):
    client.post("/learnings", json={"title": "t", "takeaway": "k"}, headers=auth_headers)
    items = client.get("/learnings", headers=auth_headers).json()["items"]
    assert items[0]["rewards"] is None


def test_me_has_password_and_social_profiles(client, auth_headers):
    body = client.get("/users/me", headers=auth_headers).json()
    assert body["has_password"] is True
    assert body["social_profiles"] == []
    client.put(
        "/users/me/social-profiles",
        json=[{"platform": "GITHUB", "url": "https://github.com/a"}],
        headers=auth_headers,
    )
    body = client.get("/users/me", headers=auth_headers).json()
    assert [{"platform": p["platform"], "url": p["url"]} for p in body["social_profiles"]] == [
        {"platform": "GITHUB", "url": "https://github.com/a"}
    ]
    assert body["social_profiles"][0]["id"]


def test_patch_me_returns_new_fields(client, auth_headers):
    response = client.patch("/users/me", json={"bio": "hi"}, headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["has_password"] is True
    assert body["social_profiles"] == []


def test_post_with_own_habit_log(client, auth_headers, habit):
    log_id = log_habit(client, auth_headers, habit)
    assert post_with_log(client, auth_headers, log_id).status_code == 201


def test_post_with_other_users_habit_log(client, auth_headers, habit):
    log_id = log_habit(client, auth_headers, habit)
    other = register(client)
    assert post_with_log(client, other, log_id).status_code == 422


def test_post_with_unknown_habit_log(client, auth_headers):
    assert post_with_log(client, auth_headers, str(uuid.uuid4())).status_code == 422


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"title": "Shipped it"}, 201),
        ({"title": "  ", "content": "  "}, 422),
        ({}, 422),
        ({"content": "Just text"}, 201),
    ],
)
def test_post_body_is_optional_but_post_is_not_empty(client, auth_headers, body, expected):
    response = client.post(
        "/social/posts", json={**body, "publishing_type": "PUBLIC"}, headers=auth_headers
    )
    assert response.status_code == expected
    if expected == 201:
        assert response.json()["content"] == body.get("content", "")
