import uuid

from test_social_posts import follow, make_post, register, set_status


def take_habit(client, headers, fixtures, name, publishing_type):
    created = client.post(
        "/habits/templates",
        json={
            "category_id": str(fixtures["category"].id),
            "name": name,
            "icon_id": str(fixtures["icon"].id),
            "habit_type": "POSITIVE",
            "unit_id": str(fixtures["unit"].id),
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    template_id = created.json()["id"]
    taken = client.post(
        "/habits",
        json={
            "template_id": template_id,
            "target_value": 5.0,
            "target_type": "DAILY",
            "publishing_type": publishing_type,
        },
        headers=headers,
    )
    assert taken.status_code == 201, taken.text
    return template_id


def make_learning(client, headers, publishing_type):
    response = client.post(
        "/learnings",
        json={"title": f"L-{publishing_type}", "takeaway": "x", "publishing_type": publishing_type},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def seeded_owner(client, fixtures):
    name, owner = register(client)
    habits = {
        kind: take_habit(client, owner, fixtures, f"H{kind}{uuid.uuid4().hex[:4]}", kind)
        for kind in ("PUBLIC", "FRIENDS", "PRIVATE")
    }
    for kind in ("PUBLIC", "FRIENDS", "PRIVATE"):
        make_learning(client, owner, kind)
    return name, owner, habits


def test_anonymous_profile_matches_stranger(client, habit_fixtures):
    name, _, habits = seeded_owner(client, habit_fixtures)
    _, stranger = register(client)

    anonymous = client.get(f"/users/profile/{name}")
    assert anonymous.status_code == 200, anonymous.text
    as_stranger = client.get(f"/users/profile/{name}", headers=stranger).json()
    data = anonymous.json()

    assert data["mine"] is False
    assert data["you_follow"] is False and data["follows_you"] is False
    assert "email" not in data
    assert [item["template_id"] for item in data["user_progress"]["PUBLIC"]] == [habits["PUBLIC"]]
    for key in ("user_progress", "learnings", "goals", "tasks", "progress_trackers"):
        assert data[key]["FRIENDS"] == [] and data[key]["PRIVATE"] == []
    assert data["user_progress"] == as_stranger["user_progress"]
    assert data["learnings"] == as_stranger["learnings"]
    assert data["habit_templates"] == []


def test_anonymous_profile_hidden_for_inactive_accounts(client, db):
    for status in ("SUSPENDED", "DELETED", "INACTIVE"):
        name, _ = register(client)
        set_status(db, name, status)
        assert client.get(f"/users/profile/{name}").status_code == 404
        assert client.get(f"/users/{name}/followers").status_code == 404
        assert client.get(f"/social/users/{name}/posts").status_code == 404


def test_anonymous_follow_lists(client, db):
    name, owner = register(client)
    fan_name, fan = register(client)
    gone_name, gone = register(client)
    follow(client, fan, name)
    follow(client, gone, name)
    follow(client, owner, fan_name)
    set_status(db, gone_name, "SUSPENDED")

    followers = client.get(f"/users/{name}/followers")
    assert followers.status_code == 200, followers.text
    items = followers.json()["items"]
    assert [item["username"] for item in items] == [fan_name]
    assert items[0]["you_follow"] is False and items[0]["follows_you"] is False

    following = client.get(f"/users/{name}/following")
    assert following.status_code == 200
    assert [item["username"] for item in following.json()["items"]] == [fan_name]


def test_anonymous_user_posts_only_public(client):
    name, owner = register(client)
    public = make_post(client, owner, "PUBLIC")
    make_post(client, owner, "FRIENDS")
    make_post(client, owner, "PRIVATE")

    response = client.get(f"/social/users/{name}/posts")
    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [public]


def test_anonymous_habit_stats_only_public(client, habit_fixtures):
    name, _, habits = seeded_owner(client, habit_fixtures)
    ok = client.get(f"/habits/users/{name}/{habits['PUBLIC']}/stats/processed")
    assert ok.status_code == 200, ok.text
    for kind in ("FRIENDS", "PRIVATE"):
        hidden = client.get(f"/habits/users/{name}/{habits[kind]}/stats/processed")
        assert hidden.status_code == 404


def test_anonymous_templates_only_approved(client, db, habit_fixtures):
    from app.models.habits.habit_templates import HabitTemplate

    _, owner, habits = seeded_owner(client, habit_fixtures)
    approved = habits["PUBLIC"]
    unapproved = habits["FRIENDS"]
    db.query(HabitTemplate).filter(HabitTemplate.id == approved).update({"is_approved": True})
    db.commit()

    for template_id, expected in ((approved, True), (unapproved, False)):
        name = db.get(HabitTemplate, uuid.UUID(template_id)).name
        listed = client.get("/habits/templates", params={"search_query": name})
        assert listed.status_code == 200, listed.text
        ids = {item["id"] for item in listed.json()["items"]}
        assert (template_id in ids) is expected

    assert client.get(f"/habits/templates/{approved}").status_code == 200
    assert client.get(f"/habits/templates/{unapproved}").status_code == 404
    assert client.get(f"/habits/templates/{unapproved}", headers=owner).status_code == 200
    assert client.get("/habits/templates/me").status_code == 401


def test_anonymous_categories(client, habit_fixtures):
    response = client.get("/categories", params={"size": 100})
    assert response.status_code == 200, response.text
    assert response.json()["total"] >= 1
