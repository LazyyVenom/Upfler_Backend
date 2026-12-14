import uuid

import pytest


def register(client):
    suffix = uuid.uuid4().hex[:8]
    name = f"ab{suffix}"
    body = client.post(
        "/auth/register",
        json={
            "email": f"{name}@example.com",
            "username": name,
            "first_name": "Abuse",
            "password": "password123",
        },
    ).json()
    return {"Authorization": f"Bearer {body['access_token']}"}, name


def user_row(db, name):
    from app.models.users import User

    return db.query(User).filter(User.username == name).one()


def test_streak_day_xp_capped_at_100_per_day(client, db):
    from app.models.rewards import RewardEvent, RewardSource
    from app.services.rewards import award

    _, name = register(client)
    user = user_row(db, name)
    for index in range(8):
        award(db, user, RewardSource.STREAK_DAY, f"streak-{index}")
    db.commit()
    total = sum(
        row.xp
        for row in db.query(RewardEvent).filter(
            RewardEvent.user_id == user.id,
            RewardEvent.source_type == RewardSource.STREAK_DAY.value,
        )
    )
    assert total == 100


def take(client, headers, habit_fixtures, index):
    template = client.post(
        "/habits/templates",
        json={
            "category_id": str(habit_fixtures["category"].id),
            "name": f"Habit {index}",
            "icon_id": str(habit_fixtures["icon"].id),
            "habit_type": "POSITIVE",
            "unit_id": str(habit_fixtures["unit"].id),
        },
        headers=headers,
    ).json()["id"]
    response = client.post(
        "/habits",
        json={"template_id": template, "target_value": 1.0, "target_type": "DAILY"},
        headers=headers,
    )
    return template, response


def test_active_habits_capped_at_30(client, habit_fixtures):
    headers, _ = register(client)
    templates = []
    for index in range(30):
        template, response = take(client, headers, habit_fixtures, index)
        assert response.status_code == 201, response.text
        templates.append(template)
    _, extra = take(client, headers, habit_fixtures, 31)
    assert extra.status_code == 409
    assert extra.json()["detail"] == "You can have at most 30 active habits"

    retake = client.post(
        "/habits",
        json={"template_id": templates[0], "target_value": 2.0, "target_type": "DAILY"},
        headers=headers,
    )
    assert retake.status_code == 201

    assert client.delete(f"/habits/{templates[0]}", headers=headers).status_code == 204
    _, again = take(client, headers, habit_fixtures, 32)
    assert again.status_code == 201


def board_score(client, headers, name, category):
    body = client.get(
        f"/leaderboards?category={category}&period=ALL&size=100", headers=headers
    ).json()
    return next(row["score"] for row in body["items"] if row["username"] == name)


def test_tasks_leaderboard_counts_at_most_20_per_day(client):
    headers, name = register(client)
    for index in range(23):
        task = client.post(
            "/tasks", json={"title": f"t{index}", "publishing_type": "PUBLIC"}, headers=headers
        ).json()
        client.patch(f"/tasks/{task['id']}", json={"completed": True}, headers=headers)
    assert board_score(client, headers, name, "TASKS") == 20


def test_learnings_leaderboard_counts_at_most_20_per_day(client):
    headers, name = register(client)
    for index in range(22):
        response = client.post(
            "/learnings", json={"title": f"l{index}", "takeaway": "x", "publishing_type": "PUBLIC"}, headers=headers
        )
        assert response.status_code == 201
    assert board_score(client, headers, name, "LEARNINGS") == 20


def test_leaderboard_under_cap_counts_everything(client):
    headers, name = register(client)
    for index in range(3):
        client.post("/learnings", json={"title": f"l{index}", "takeaway": "x", "publishing_type": "PUBLIC"}, headers=headers)
    assert board_score(client, headers, name, "LEARNINGS") == 3


def unread(client, headers):
    return client.get("/notifications/unread-count", headers=headers).json()["count"]


def test_follow_toggle_does_not_renotify_within_24h(client):
    alice, _ = register(client)
    bob, bob_name = register(client)
    client.put(f"/users/me/following/{bob_name}", headers=alice)
    assert unread(client, bob) == 1
    client.post("/notifications/read-all", headers=bob)
    for _ in range(3):
        client.delete(f"/users/me/following/{bob_name}", headers=alice)
        client.put(f"/users/me/following/{bob_name}", headers=alice)
    assert unread(client, bob) == 0
    assert len(client.get("/notifications", headers=bob).json()["items"]) == 1


def test_reaction_toggle_does_not_renotify_within_24h(client):
    alice, _ = register(client)
    bob, _ = register(client)
    post_id = client.post(
        "/social/posts", json={"content": "x", "publishing_type": "PUBLIC"}, headers=bob
    ).json()["id"]
    react = f"/social/posts/{post_id}/react"
    client.post(react, json={"reaction_type": "FIRE"}, headers=alice)
    assert unread(client, bob) == 1
    client.post("/notifications/read-all", headers=bob)
    for _ in range(3):
        client.post(react, json={"reaction_type": "FIRE"}, headers=alice)
        client.post(react, json={"reaction_type": "FIRE"}, headers=alice)
    assert unread(client, bob) == 0


def test_follow_renotifies_after_24h(client, db):
    from datetime import UTC, datetime, timedelta

    from app.models.notifications import Notification

    alice, _ = register(client)
    bob, bob_name = register(client)
    client.put(f"/users/me/following/{bob_name}", headers=alice)
    client.post("/notifications/read-all", headers=bob)
    bob_id = user_row(db, bob_name).id
    row = db.query(Notification).filter(Notification.user_id == bob_id).one()
    row.created_at = datetime.now(UTC) - timedelta(hours=25)
    db.commit()
    client.delete(f"/users/me/following/{bob_name}", headers=alice)
    client.put(f"/users/me/following/{bob_name}", headers=alice)
    assert unread(client, bob) == 1


@pytest.mark.parametrize(
    "url",
    ["javascript:alert(1)", "ftp://example.com/file", "data:text/html,hi", "file:///etc/passwd"],
)
def test_social_links_must_be_http(client, url):
    headers, _ = register(client)
    response = client.put(
        "/users/me/social-profiles", json=[{"platform": "WEBSITE", "url": url}], headers=headers
    )
    assert response.status_code == 422


@pytest.mark.parametrize("url", ["https://example.com/me", "http://example.com"])
def test_social_links_accept_http_and_https(client, url):
    headers, _ = register(client)
    response = client.put(
        "/users/me/social-profiles", json=[{"platform": "WEBSITE", "url": url}], headers=headers
    )
    assert response.status_code == 200
