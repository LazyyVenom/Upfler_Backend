def register(client, name):
    token = client.post(
        "/auth/register",
        json={
            "email": f"{name}@example.com",
            "username": name,
            "first_name": "B",
            "password": "password123",
        },
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def post(client, headers, publishing_type="PUBLIC"):
    return client.post(
        "/social/posts",
        json={"content": "hello", "publishing_type": publishing_type},
        headers=headers,
    ).json()["id"]


def test_bookmark_post_roundtrip(client, auth_headers):
    post_id = post(client, auth_headers)
    assert client.put(f"/bookmarks/POST/{post_id}", headers=auth_headers).status_code == 204
    assert client.put(f"/bookmarks/POST/{post_id}", headers=auth_headers).status_code == 204
    page = client.get("/bookmarks", headers=auth_headers).json()
    assert page["total"] == 1
    assert page["items"][0]["content"] == "hello"
    assert client.delete(f"/bookmarks/POST/{post_id}", headers=auth_headers).status_code == 204
    assert client.get("/bookmarks", headers=auth_headers).json()["total"] == 0


def test_feed_marks_bookmarked_posts(client, auth_headers):
    post_id = post(client, auth_headers)
    client.put(f"/bookmarks/POST/{post_id}", headers=auth_headers)
    feed = client.get("/social/feed?filter=my_logs", headers=auth_headers).json()
    assert next(p for p in feed["items"] if p["id"] == post_id)["is_bookmarked"] is True


def test_cannot_bookmark_private_post_of_other_user(client, auth_headers):
    other = register(client, "bmother")
    private_id = post(client, other, "PRIVATE")
    assert client.put(f"/bookmarks/POST/{private_id}", headers=auth_headers).status_code == 404


def test_deleted_post_disappears_from_bookmarks(client, auth_headers):
    post_id = post(client, auth_headers)
    client.put(f"/bookmarks/POST/{post_id}", headers=auth_headers)
    client.delete(f"/social/posts/{post_id}", headers=auth_headers)
    assert client.get("/bookmarks", headers=auth_headers).json()["total"] == 0


def test_bookmark_template(client, auth_headers, habit):
    assert client.put(f"/bookmarks/HABIT_TEMPLATE/{habit}", headers=auth_headers).status_code == 204
    items = client.get("/bookmarks?type=HABIT_TEMPLATE", headers=auth_headers).json()["items"]
    assert items[0]["title"] == "Run"


def test_unknown_target_404(client, auth_headers):
    missing = "00000000-0000-0000-0000-000000000000"
    assert client.put(f"/bookmarks/POST/{missing}", headers=auth_headers).status_code == 404


def test_deleted_author_post_hidden_and_not_bookmarkable(client, auth_headers, db):
    from datetime import UTC, datetime

    from app.models.users import AccountStatus, User

    other = register(client, "bmgone")
    saved_id = post(client, other)
    unsaved_id = post(client, other)
    client.put(f"/bookmarks/POST/{saved_id}", headers=auth_headers)
    assert client.get("/bookmarks", headers=auth_headers).json()["total"] == 1

    user = db.query(User).filter(User.username == "bmgone").one()
    user.account_status = AccountStatus.DELETED
    user.deleted_at = datetime.now(UTC)
    db.commit()

    assert client.get("/bookmarks", headers=auth_headers).json()["total"] == 0
    assert client.put(f"/bookmarks/POST/{unsaved_id}", headers=auth_headers).status_code == 404
