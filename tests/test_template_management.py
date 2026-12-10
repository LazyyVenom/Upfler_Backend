import uuid

from _clock import utc_today


def register(client):
    suffix = uuid.uuid4().hex[:8]
    token = client.post(
        "/auth/register",
        json={
            "email": f"{suffix}@example.com",
            "username": f"u{suffix}",
            "first_name": "O",
            "password": "password123",
        },
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def new_template(client, headers, fixtures, name="Stretch"):
    response = client.post(
        "/habits/templates",
        json={
            "category_id": str(fixtures["category"].id),
            "name": name,
            "habit_type": "POSITIVE",
            "unit_id": str(fixtures["unit"].id),
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def approve(db, template_id):
    from app.models.habits.habit_templates import HabitTemplate

    db.query(HabitTemplate).filter(HabitTemplate.id == template_id).update({"is_approved": True})
    db.commit()


def test_owner_sees_is_owner_flag(client, auth_headers, habit_fixtures):
    template_id = new_template(client, auth_headers, habit_fixtures)
    body = client.get(f"/habits/templates/{template_id}", headers=auth_headers).json()
    assert body["is_owner"] is True
    assert body["category_id"] == str(habit_fixtures["category"].id)
    assert body["unit_id"] == str(habit_fixtures["unit"].id)
    mine = client.get("/habits/templates/me", headers=auth_headers).json()["items"]
    assert [t["is_owner"] for t in mine] == [True]


def test_owner_can_rename_template(client, auth_headers, habit_fixtures):
    template_id = new_template(client, auth_headers, habit_fixtures)
    response = client.patch(
        f"/habits/templates/{template_id}",
        json={"name": "  Morning Stretch ", "habit_type": "NEUTRAL"},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["name"] == "Morning Stretch"
    assert response.json()["habit_type"] == "NEUTRAL"
    mine = client.get("/habits/templates/me", headers=auth_headers).json()["items"]
    assert [t["name"] for t in mine] == ["Morning Stretch"]


def test_rename_rejects_blank_name_and_unknown_category(client, auth_headers, habit_fixtures):
    template_id = new_template(client, auth_headers, habit_fixtures)
    url = f"/habits/templates/{template_id}"
    assert client.patch(url, json={"name": "   "}, headers=auth_headers).status_code == 422
    assert client.patch(url, json={"name": ""}, headers=auth_headers).status_code == 422
    missing = {"category_id": str(uuid.uuid4())}
    assert client.patch(url, json=missing, headers=auth_headers).status_code == 404


def test_non_owner_cannot_edit_or_delete(client, auth_headers, habit_fixtures, db):
    template_id = new_template(client, auth_headers, habit_fixtures)
    other = register(client)
    url = f"/habits/templates/{template_id}"
    assert client.patch(url, json={"name": "Hijack"}, headers=other).status_code == 404
    assert client.delete(url, headers=other).status_code == 404
    approve(db, template_id)
    assert client.get(url, headers=other).json()["is_owner"] is False
    assert client.patch(url, json={"name": "Hijack"}, headers=other).status_code == 403
    assert client.delete(url, headers=other).status_code == 403
    assert client.get(url, headers=other).json()["name"] == "Stretch"


def test_anonymous_cannot_edit_or_delete(client, auth_headers, habit_fixtures):
    template_id = new_template(client, auth_headers, habit_fixtures)
    url = f"/habits/templates/{template_id}"
    assert client.patch(url, json={"name": "x"}).status_code == 401
    assert client.delete(url).status_code == 401


def test_published_template_is_locked_for_owner(client, auth_headers, habit_fixtures, db):
    template_id = new_template(client, auth_headers, habit_fixtures)
    approve(db, template_id)
    url = f"/habits/templates/{template_id}"
    assert client.patch(url, json={"name": "New"}, headers=auth_headers).status_code == 409
    assert client.delete(url, headers=auth_headers).status_code == 409


def test_owner_deletes_unused_template(client, auth_headers, habit_fixtures):
    template_id = new_template(client, auth_headers, habit_fixtures)
    url = f"/habits/templates/{template_id}"
    assert client.delete(url, headers=auth_headers).status_code == 204
    assert client.get(url, headers=auth_headers).status_code == 404
    assert client.get("/habits/templates/me", headers=auth_headers).json()["items"] == []
    listed = client.get("/habits/templates?search_query=Stretch", headers=auth_headers).json()
    assert template_id not in [t["id"] for t in listed["items"]]
    assert client.delete(url, headers=auth_headers).status_code == 404


def test_delete_removes_owner_adoption_logs_and_bookmark(client, auth_headers, habit_fixtures, db):
    from app.models.bookmarks import Bookmark
    from app.models.habits.habit_loggings import HabitLogging
    from app.models.habits.user_habits import UserHabit

    template_id = new_template(client, auth_headers, habit_fixtures)
    taken = client.post(
        "/habits",
        json={
            "template_id": template_id,
            "target_value": 1.0,
            "target_type": "DAILY",
            "publishing_type": "PRIVATE",
        },
        headers=auth_headers,
    )
    assert taken.status_code == 201
    logged = client.post(
        "/habits/logs",
        json={"template_id": template_id, "value": 1.0, "date": utc_today().isoformat()},
        headers=auth_headers,
    )
    assert logged.status_code == 200, logged.text
    bookmark_url = f"/bookmarks/HABIT_TEMPLATE/{template_id}"
    assert client.put(bookmark_url, headers=auth_headers).status_code == 204

    assert (
        client.delete(f"/habits/templates/{template_id}", headers=auth_headers).status_code == 204
    )
    db.expire_all()
    assert db.query(UserHabit).filter(UserHabit.template_id == template_id).count() == 0
    assert db.query(HabitLogging).filter(HabitLogging.template_id == template_id).count() == 0
    assert db.query(Bookmark).filter(Bookmark.target_id == template_id).count() == 0
    habits = client.get("/habits/me", headers=auth_headers).json()
    assert template_id not in [h["template_id"] for h in habits]


def test_delete_blocked_when_someone_else_uses_it(client, auth_headers, habit_fixtures, db):
    template_id = new_template(client, auth_headers, habit_fixtures)
    other = register(client)
    approve(db, template_id)
    taken = client.post(
        "/habits",
        json={
            "template_id": template_id,
            "target_value": 1.0,
            "target_type": "DAILY",
            "publishing_type": "PRIVATE",
        },
        headers=other,
    )
    assert taken.status_code == 201
    from app.models.habits.habit_templates import HabitTemplate

    db.query(HabitTemplate).filter(HabitTemplate.id == template_id).update({"is_approved": False})
    db.commit()
    response = client.delete(f"/habits/templates/{template_id}", headers=auth_headers)
    assert response.status_code == 409
    assert "Other people" in response.json()["detail"]
    assert client.get(f"/habits/templates/{template_id}", headers=auth_headers).status_code == 200


def test_removing_adoption_keeps_template(client, auth_headers, habit, habit_fixtures):
    assert client.delete(f"/habits/{habit}", headers=auth_headers).status_code == 204
    mine = client.get("/habits/templates/me", headers=auth_headers).json()["items"]
    assert [t["id"] for t in mine] == [habit]
