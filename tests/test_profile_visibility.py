import os
import subprocess
import sys
import uuid
from pathlib import Path

import sqlalchemy as sa
from _db import ADMIN_URL, drop_database
from test_social_posts import follow, register

ROOT = Path(__file__).resolve().parent.parent


def make_tracker(client, headers, publishing_type=None):
    body = {"title": f"T-{publishing_type}", "target_value": 10}
    if publishing_type:
        body["publishing_type"] = publishing_type
    response = client.post("/progress-trackers", json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def make_learning(client, headers, publishing_type=None):
    body = {"title": f"L-{publishing_type}", "takeaway": "x"}
    if publishing_type:
        body["publishing_type"] = publishing_type
    response = client.post("/learnings", json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def seed(client):
    owner_name, owner = register(client)
    for kind in ("PRIVATE", "FRIENDS", "PUBLIC"):
        make_tracker(client, owner, kind)
        make_learning(client, owner, kind)
    return owner_name, owner


def profile(client, name, headers):
    response = client.get(f"/users/profile/{name}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def visible(data, key):
    return {kind: len(items) for kind, items in data[key].items()}


def test_owner_sees_all(client):
    name, owner = seed(client)
    data = profile(client, name, owner)
    for key in ("progress_trackers", "learnings"):
        assert visible(data, key) == {"PRIVATE": 1, "PUBLIC": 1, "FRIENDS": 1}


def test_stranger_sees_only_public(client):
    name, _ = seed(client)
    _, stranger = register(client)
    data = profile(client, name, stranger)
    for key in ("progress_trackers", "learnings"):
        assert visible(data, key) == {"PRIVATE": 0, "PUBLIC": 1, "FRIENDS": 0}


def test_one_way_follower_sees_only_public(client):
    name, _ = seed(client)
    _, fan = register(client)
    follow(client, fan, name)
    data = profile(client, name, fan)
    for key in ("progress_trackers", "learnings"):
        assert visible(data, key) == {"PRIVATE": 0, "PUBLIC": 1, "FRIENDS": 0}


def test_mutual_follower_sees_friends_not_private(client):
    name, owner = seed(client)
    friend_name, friend = register(client)
    follow(client, friend, name)
    follow(client, owner, friend_name)
    data = profile(client, name, friend)
    for key in ("progress_trackers", "learnings"):
        assert visible(data, key) == {"PRIVATE": 0, "PUBLIC": 1, "FRIENDS": 1}
        assert "PRIVATE" in data[key] and data[key]["PRIVATE"] == []


def test_private_never_leaks_in_response_body(client):
    name, owner = register(client)
    tracker = make_tracker(client, owner, "PRIVATE")
    learning = make_learning(client, owner, "PRIVATE")
    friend_name, friend = register(client)
    follow(client, friend, name)
    follow(client, owner, friend_name)
    body = client.get(f"/users/profile/{name}", headers=friend).text
    assert tracker["id"] not in body
    assert learning["id"] not in body


def test_create_defaults_to_private(client):
    _, headers = register(client)
    assert make_tracker(client, headers)["publishing_type"] == "PRIVATE"
    assert make_learning(client, headers)["publishing_type"] == "PRIVATE"


def test_update_publishing_type(client):
    name, owner = register(client)
    tracker = make_tracker(client, owner)
    learning = make_learning(client, owner)
    patched = client.patch(
        f"/progress-trackers/{tracker['id']}", json={"publishing_type": "PUBLIC"}, headers=owner
    )
    assert patched.status_code == 200 and patched.json()["publishing_type"] == "PUBLIC"
    patched = client.patch(
        f"/learnings/{learning['id']}", json={"publishing_type": "PUBLIC"}, headers=owner
    )
    assert patched.status_code == 200 and patched.json()["publishing_type"] == "PUBLIC"
    _, stranger = register(client)
    data = profile(client, name, stranger)
    assert len(data["progress_trackers"]["PUBLIC"]) == 1
    assert len(data["learnings"]["PUBLIC"]) == 1


def test_deleted_learning_not_on_profile(client):
    name, owner = register(client)
    learning = make_learning(client, owner, "PUBLIC")
    assert client.delete(f"/learnings/{learning['id']}", headers=owner).status_code == 204
    assert profile(client, name, owner)["learnings"]["PUBLIC"] == []


def test_existing_rows_migrate_to_private():
    name = f"upfler_mig_{uuid.uuid4().hex[:8]}"
    admin = sa.create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(sa.text(f'CREATE DATABASE "{name}"'))
    url = ADMIN_URL.rsplit("/", 1)[0] + f"/{name}"

    def alembic(*args):
        result = subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=ROOT,
            env={**os.environ, "DATABASE_URL": url},
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stderr

    engine = sa.create_engine(url)
    try:
        alembic("upgrade", "a1c0e5f00117")
        with engine.begin() as conn:
            uid = conn.execute(
                sa.text(
                    "INSERT INTO users (username, email, first_name) "
                    "VALUES ('mv', 'mv@example.com', 'Mv') RETURNING id"
                )
            ).scalar()
            conn.execute(
                sa.text(
                    "INSERT INTO progress_trackers (user_id, title, target_value) "
                    "VALUES (:u, 't', 5)"
                ),
                {"u": uid},
            )
            conn.execute(
                sa.text("INSERT INTO learnings (user_id, title, takeaway) VALUES (:u, 'l', 'x')"),
                {"u": uid},
            )
        alembic("upgrade", "head")
        with engine.connect() as conn:
            for table in ("progress_trackers", "learnings"):
                value = conn.execute(sa.text(f"SELECT publishing_type::text FROM {table}")).scalar()
                assert value == "PRIVATE"
    finally:
        engine.dispose()
        drop_database(admin, name)
        admin.dispose()
