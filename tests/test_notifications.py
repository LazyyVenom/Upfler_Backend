def register(client, name):
    body = client.post(
        "/auth/register",
        json={
            "email": f"{name}@example.com",
            "username": name,
            "first_name": name,
            "password": "password123",
        },
    ).json()
    return {"Authorization": f"Bearer {body['access_token']}"}, name


def test_follow_creates_notification(client):
    alice, _ = register(client, "nalice")
    bob, bob_name = register(client, "nbob")
    client.put(f"/users/me/following/{bob_name}", headers=alice)
    items = client.get("/notifications", headers=bob).json()["items"]
    assert items[0]["type"] == "FOLLOW"
    assert items[0]["actor"]["username"] == "nalice"
    assert client.get("/notifications/unread-count", headers=bob).json()["count"] == 1


def test_reaction_dedupes_and_unreact_retracts(client):
    alice, _ = register(client, "ralice")
    bob, _ = register(client, "rbob")
    post_id = client.post(
        "/social/posts", json={"content": "x", "publishing_type": "PUBLIC"}, headers=bob
    ).json()["id"]
    client.post(f"/social/posts/{post_id}/react", json={"reaction_type": "FIRE"}, headers=alice)
    client.post(f"/social/posts/{post_id}/react", json={"reaction_type": "CLAP"}, headers=alice)
    assert client.get("/notifications/unread-count", headers=bob).json()["count"] == 1
    client.post(f"/social/posts/{post_id}/react", json={"reaction_type": "CLAP"}, headers=alice)
    assert client.get("/notifications/unread-count", headers=bob).json()["count"] == 0


def test_self_reaction_does_not_notify(client):
    bob, _ = register(client, "sbob")
    post_id = client.post(
        "/social/posts", json={"content": "x", "publishing_type": "PUBLIC"}, headers=bob
    ).json()["id"]
    client.post(f"/social/posts/{post_id}/react", json={"reaction_type": "FIRE"}, headers=bob)
    assert client.get("/notifications/unread-count", headers=bob).json()["count"] == 0


def test_social_alerts_off_suppresses(client):
    alice, _ = register(client, "palice")
    bob, bob_name = register(client, "pbob")
    client.patch("/users/me/notification-preferences", json={"social_alerts": False}, headers=bob)
    client.put(f"/users/me/following/{bob_name}", headers=alice)
    assert client.get("/notifications/unread-count", headers=bob).json()["count"] == 0


def test_mark_read_read_all_delete(client):
    alice, _ = register(client, "malice")
    bob, bob_name = register(client, "mbob")
    carol, _ = register(client, "mcarol")
    client.put(f"/users/me/following/{bob_name}", headers=alice)
    client.put(f"/users/me/following/{bob_name}", headers=carol)
    items = client.get("/notifications", headers=bob).json()["items"]
    client.patch(f"/notifications/{items[0]['id']}", json={"read": True}, headers=bob)
    assert client.get("/notifications/unread-count", headers=bob).json()["count"] == 1
    client.post("/notifications/read-all", headers=bob)
    assert client.get("/notifications/unread-count", headers=bob).json()["count"] == 0
    assert client.delete(f"/notifications/{items[1]['id']}", headers=bob).status_code == 204
    assert client.delete(f"/notifications/{items[1]['id']}", headers=alice).status_code == 404


def test_level_up_notifies(client, auth_headers, db):
    from app.db.seed import seed_levels_table

    seed_levels_table(db)
    for index in range(4):
        task = client.post("/tasks", json={"title": f"lv{index}"}, headers=auth_headers).json()
        client.patch(f"/tasks/{task['id']}", json={"completed": True}, headers=auth_headers)
    types = [n["type"] for n in client.get("/notifications", headers=auth_headers).json()["items"]]
    assert "LEVEL_UP" in types


def test_inactive_actor_notifications_hidden(client, db):
    from app.models.users import AccountStatus, User

    alice, _ = register(client, "xalice")
    bob, bob_name = register(client, "xbob")
    client.put(f"/users/me/following/{bob_name}", headers=alice)
    assert client.get("/notifications/unread-count", headers=bob).json()["count"] == 1
    db.query(User).filter(User.username == "xalice").update(
        {User.account_status: AccountStatus.SUSPENDED}
    )
    db.commit()
    assert client.get("/notifications", headers=bob).json()["items"] == []
    assert client.get("/notifications/unread-count", headers=bob).json()["count"] == 0


def make_post(client, headers):
    return client.post(
        "/social/posts", json={"content": "x", "publishing_type": "PUBLIC"}, headers=headers
    ).json()["id"]


def test_parallel_identical_reactions_never_500(client):
    from concurrent.futures import ThreadPoolExecutor

    bob, _ = register(client, "rcbob")
    post_id = make_post(client, bob)
    reactors = [register(client, f"rcalice{index}")[0] for index in range(4)]

    def react(headers):
        return client.post(
            f"/social/posts/{post_id}/react", json={"reaction_type": "FIRE"}, headers=headers
        ).status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(react, [headers for headers in reactors for _ in range(2)]))
    assert set(codes) == {200}


def test_deleted_users_reactions_are_not_counted(client):
    alice, _ = register(client, "dalice")
    bob, _ = register(client, "dbob")
    post_id = make_post(client, bob)
    client.post(f"/social/posts/{post_id}/react", json={"reaction_type": "FIRE"}, headers=alice)
    client.request("DELETE", "/users/me", json={"password": "password123"}, headers=alice)
    post = client.get(f"/social/posts/{post_id}", headers=bob).json()
    assert post["reactions"]["fire"] == 0


def test_deleting_post_removes_its_reaction_notifications(client):
    alice, _ = register(client, "dpalice")
    bob, _ = register(client, "dpbob")
    post_id = make_post(client, bob)
    client.post(f"/social/posts/{post_id}/react", json={"reaction_type": "FIRE"}, headers=alice)
    assert client.get("/notifications/unread-count", headers=bob).json()["count"] == 1
    assert client.delete(f"/social/posts/{post_id}", headers=bob).status_code == 204
    assert client.get("/notifications/unread-count", headers=bob).json()["count"] == 0
