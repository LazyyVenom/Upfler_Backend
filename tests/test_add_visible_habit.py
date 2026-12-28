import pytest
from test_template_management import new_template, register


def username_of(client, headers):
    return client.get("/users/me", headers=headers).json()["username"]


def take(client, headers, template_id, publishing_type="PUBLIC"):
    return client.post(
        "/habits",
        json={
            "template_id": template_id,
            "target_value": 2.0,
            "target_type": "DAILY",
            "publishing_type": publishing_type,
        },
        headers=headers,
    )


@pytest.fixture()
def other(client):
    return register(client)


@pytest.fixture()
def template_id(client, auth_headers, habit_fixtures):
    return new_template(client, auth_headers, habit_fixtures)


def test_public_habit_on_custom_template_can_be_added(client, auth_headers, other, template_id):
    url = f"/habits/templates/{template_id}"
    assert take(client, other, template_id).status_code == 404
    assert take(client, auth_headers, template_id).status_code == 201
    body = client.get(url, headers=other)
    assert body.status_code == 200
    assert body.json()["is_owner"] is False
    assert client.get(url).status_code == 404
    assert take(client, other, template_id).status_code == 201
    mine = client.get("/habits/me", headers=other).json()
    assert template_id in [h["template_id"] for h in mine]


def test_custom_template_stays_out_of_search(client, auth_headers, other, template_id):
    take(client, auth_headers, template_id)
    listed = client.get("/habits/templates?search_query=Stretch", headers=other).json()
    assert template_id not in [t["id"] for t in listed["items"]]


def test_private_habit_cannot_be_added(client, auth_headers, other, template_id):
    take(client, auth_headers, template_id, "PRIVATE")
    assert take(client, other, template_id).status_code == 404


def test_friends_habit_needs_mutual_follow(client, auth_headers, other, template_id):
    take(client, auth_headers, template_id, "FRIENDS")
    owner_name, other_name = username_of(client, auth_headers), username_of(client, other)
    assert client.put(f"/users/me/following/{owner_name}", headers=other).status_code < 300
    assert take(client, other, template_id).status_code == 404
    assert client.put(f"/users/me/following/{other_name}", headers=auth_headers).status_code < 300
    assert take(client, other, template_id).status_code == 201


def test_blocked_person_cannot_add(client, db, auth_headers, other, template_id):
    from app.models.users import User
    from app.services.blocks import block_user

    take(client, auth_headers, template_id)
    owner = db.query(User).filter(User.username == username_of(client, auth_headers)).one()
    block_user(db, owner, username_of(client, other))
    assert take(client, other, template_id).status_code == 404


def test_added_habit_survives_owner_going_private(client, auth_headers, other, template_id):
    take(client, auth_headers, template_id)
    take(client, other, template_id, "PRIVATE")
    take(client, auth_headers, template_id, "PRIVATE")
    assert client.get(f"/habits/templates/{template_id}", headers=other).status_code == 200
    assert take(client, other, template_id, "PRIVATE").status_code == 201


def test_owner_cannot_rename_once_others_track_it(client, auth_headers, other, template_id):
    url = f"/habits/templates/{template_id}"
    take(client, auth_headers, template_id)
    assert client.patch(url, json={"name": "Yoga"}, headers=auth_headers).status_code == 200
    take(client, other, template_id)
    response = client.patch(url, json={"name": "Hijack"}, headers=auth_headers)
    assert response.status_code == 409
    assert "Other people" in response.json()["detail"]
    assert client.get(url, headers=other).json()["name"] == "Yoga"
