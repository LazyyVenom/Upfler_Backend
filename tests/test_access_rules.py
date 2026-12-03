import threading
import uuid

from test_social_posts import follow, register


def create_template(client, headers, fixtures, name="Private Run"):
    response = client.post(
        "/habits/templates",
        json={
            "category_id": str(fixtures["category"].id),
            "name": name,
            "unit_id": str(fixtures["unit"].id),
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_cannot_take_someone_elses_unapproved_template(client, habit_fixtures):
    _, owner = register(client)
    _, other = register(client)
    template_id = create_template(client, owner, habit_fixtures)
    response = client.post(
        "/habits", json={"template_id": template_id, "target_value": 3}, headers=other
    )
    assert response.status_code == 404
    own = client.post(
        "/habits", json={"template_id": template_id, "target_value": 3}, headers=owner
    )
    assert own.status_code == 201


def test_profile_lists_only_approved_templates_to_others(client, db, habit_fixtures):
    from app.models.habits.habit_templates import HabitTemplate

    owner_name, owner = register(client)
    _, viewer = register(client)
    hidden = create_template(client, owner, habit_fixtures, "Hidden")
    shown = create_template(client, owner, habit_fixtures, "Shown")
    db.query(HabitTemplate).filter(HabitTemplate.id == shown).update({"is_approved": True})
    db.commit()

    seen = client.get(f"/users/profile/{owner_name}", headers=viewer).json()["habit_templates"]
    assert [item["id"] for item in seen] == [shown]
    mine = client.get(f"/users/profile/{owner_name}", headers=owner).json()["habit_templates"]
    assert {item["id"] for item in mine} == {hidden, shown}


def test_follow_lists_compute_flags_for_viewer(client):
    target_name, target = register(client)
    fan_name, fan = register(client)
    star_name, star = register(client)
    _, viewer = register(client)
    follow(client, fan, target_name)
    follow(client, target, star_name)
    follow(client, viewer, fan_name)

    followers = client.get(f"/users/{target_name}/followers", headers=viewer).json()["items"]
    assert [(row["username"], row["you_follow"], row["follows_you"]) for row in followers] == [
        (fan_name, True, False)
    ]
    following = client.get(f"/users/{target_name}/following", headers=viewer).json()["items"]
    assert [(row["username"], row["you_follow"], row["follows_you"]) for row in following] == [
        (star_name, False, False)
    ]
    follow(client, star, fan_name)
    mine = client.get(f"/users/{fan_name}/followers", headers=star).json()["items"]
    assert {row["username"]: row["follows_you"] for row in mine}[star_name] is False


def test_parallel_social_profile_saves_do_not_500(client, auth_headers):
    body = [
        {"platform": "GITHUB", "url": "https://github.com/me"},
        {"platform": "WEBSITE", "url": "https://example.com"},
    ]

    def save(barrier, results):
        barrier.wait()
        response = client.put("/users/me/social-profiles", json=body, headers=auth_headers)
        results.append(response.status_code)

    for _ in range(4):
        results = []
        barrier = threading.Barrier(8)
        threads = [threading.Thread(target=save, args=(barrier, results)) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert results == [200] * 8
    saved = client.get("/users/me", headers=auth_headers).json()["social_profiles"]
    assert sorted(row["platform"] for row in saved) == ["GITHUB", "WEBSITE"]


def test_parallel_password_changes_apply_once(client):
    suffix = uuid.uuid4().hex[:8]
    registered = client.post(
        "/auth/register",
        json={
            "email": f"{suffix}@example.com",
            "username": f"pw{suffix}",
            "first_name": "Pw",
            "password": "password123",
        },
    )
    headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
    results = []
    barrier = threading.Barrier(4)

    def change(index):
        barrier.wait()
        response = client.post(
            "/users/me/password",
            json={"current_password": "password123", "new_password": f"newpass{index}xyz"},
            headers=headers,
        )
        results.append(response.status_code)

    threads = [threading.Thread(target=change, args=(index,)) for index in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results.count(204) == 1, results
    assert sorted(results) == [204, 403, 403, 403]


def test_learnings_are_paginated(client, auth_headers):
    for index in range(3):
        response = client.post(
            "/learnings", json={"title": f"t{index}", "takeaway": "x"}, headers=auth_headers
        )
        assert response.status_code == 201
    page = client.get("/learnings?page=2&size=1", headers=auth_headers).json()
    assert page["total"] == 3
    assert [item["title"] for item in page["items"]] == ["t1"]
    assert client.get("/learnings?size=101", headers=auth_headers).status_code == 422


def test_missing_avatar_is_null_everywhere(client):
    name, me = register(client)
    other_name, other = register(client)
    follow(client, other, name)
    follow(client, me, other_name)
    assert client.get("/users/me", headers=me).json()["avatar_url"] is None
    assert client.get(f"/users/profile/{other_name}", headers=me).json()["avatar_url"] is None
    rows = client.get(f"/users/{name}/followers", headers=me).json()["items"]
    assert rows[0]["avatar_url"] is None
    found = client.get(f"/users/search?query={other_name}", headers=me)
    if found.status_code == 200:
        payload = found.json()
        items = payload["items"] if isinstance(payload, dict) else payload
        assert all(item["avatar_url"] is None for item in items)
    notes = client.get("/notifications", headers=me).json()
    items = notes["items"] if isinstance(notes, dict) else notes
    assert items and all(item["actor"]["avatar_url"] is None for item in items if item.get("actor"))
