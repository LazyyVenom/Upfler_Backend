import uuid


def register(client):
    suffix = uuid.uuid4().hex[:8]
    name = f"n{suffix}"
    response = client.post(
        "/auth/register",
        json={
            "email": f"{suffix}@example.com",
            "username": name,
            "first_name": "Men",
            "password": "password123",
        },
    )
    assert response.status_code == 201, response.text
    return name, {"Authorization": f"Bearer {response.json()['access_token']}"}


def make_post(client, headers, content="hello", publishing_type="PUBLIC"):
    response = client.post(
        "/social/posts",
        json={"content": content, "publishing_type": publishing_type},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def comment(client, headers, post_id, content="nice"):
    response = client.post(
        f"/social/posts/{post_id}/comments", json={"content": content}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()


def follow(client, headers, username):
    assert client.put(f"/users/me/following/{username}", headers=headers).status_code == 200


def social(client, headers, type_=None):
    items = client.get("/notifications?size=100", headers=headers).json()["items"]
    items = [item for item in items if item["type"] in ("COMMENT", "MENTION")]
    if type_:
        items = [item for item in items if item["type"] == type_]
    return items


def unread(client, headers):
    return client.get("/notifications/unread-count", headers=headers).json()["count"]


def test_post_mention_notifies_with_payload(client):
    author_name, author = register(client)
    target_name, target = register(client)
    text = f"shout out to @{target_name.upper()} for the help " + "x" * 200
    post = make_post(client, author, text)
    assert post["mentions"] == [target_name]

    items = social(client, target)
    assert len(items) == 1
    item = items[0]
    assert item["type"] == "MENTION"
    assert item["category"] == "SOCIAL"
    assert item["entity_id"] == post["id"]
    assert item["actor"]["username"] == author_name
    assert item["payload"] == {"post_id": post["id"], "comment_id": None, "snippet": text[:120]}
    assert unread(client, target) == 1


def test_self_and_unknown_mentions_ignored(client, db):
    author_name, author = register(client)
    post = make_post(client, author, f"me @{author_name} and @ghost_user_zz")
    assert post["mentions"] == [author_name]
    assert social(client, author) == []


def test_post_mention_respects_visibility(client):
    author_name, author = register(client)
    friend_name, friend = register(client)
    fan_name, fan = register(client)
    stranger_name, stranger = register(client)
    follow(client, author, friend_name)
    follow(client, friend, author_name)
    follow(client, fan, author_name)

    make_post(client, author, f"@{friend_name} @{fan_name} @{stranger_name}", "FRIENDS")
    assert len(social(client, friend, "MENTION")) == 1
    assert social(client, fan) == []
    assert social(client, stranger) == []

    make_post(client, author, f"@{friend_name} private", "PRIVATE")
    assert len(social(client, friend, "MENTION")) == 1


def test_blocked_pair_not_notified(client):
    author_name, author = register(client)
    target_name, target = register(client)
    assert client.post(f"/users/{author_name}/block", headers=target).status_code == 204
    post = make_post(client, author, f"hi @{target_name}")
    assert social(client, target) == []
    assert post["mentions"] == []


def test_comment_notifies_post_owner_grouped_per_commenter(client):
    owner_name, owner = register(client)
    a_name, a = register(client)
    post = make_post(client, owner)
    comment(client, owner, post["id"], "my own")
    assert social(client, owner) == []

    first = comment(client, a, post["id"], "one")
    comment(client, a, post["id"], "two")
    last = comment(client, a, post["id"], "three")
    items = social(client, owner, "COMMENT")
    assert len(items) == 1
    assert items[0]["entity_id"] == post["id"]
    assert items[0]["actor"]["username"] == a_name
    assert items[0]["payload"] == {
        "post_id": post["id"],
        "comment_id": last["id"],
        "snippet": "three",
    }
    assert first["id"] != last["id"]


def test_comment_mentions(client):
    owner_name, owner = register(client)
    a_name, a = register(client)
    b_name, b = register(client)
    post = make_post(client, owner)
    created = comment(client, a, post["id"], f"@{b_name} and @{owner_name} look")
    assert created["mentions"] == [b_name, owner_name]

    mentions = social(client, b, "MENTION")
    assert len(mentions) == 1
    assert mentions[0]["entity_id"] == created["id"]
    assert mentions[0]["payload"]["comment_id"] == created["id"]
    assert mentions[0]["payload"]["post_id"] == post["id"]

    owner_items = social(client, owner)
    assert [item["type"] for item in owner_items] == ["COMMENT"]


def test_comment_mention_on_friends_post_needs_visibility(client):
    owner_name, owner = register(client)
    friend_name, friend = register(client)
    _, outsider = register(client)
    outsider_name = client.get("/users/me", headers=outsider).json()["username"]
    follow(client, owner, friend_name)
    follow(client, friend, owner_name)
    post = make_post(client, owner, "friends only", "FRIENDS")
    comment(client, friend, post["id"], f"@{outsider_name} see this")
    assert social(client, outsider) == []


def test_delete_comment_retracts_its_notifications(client):
    owner_name, owner = register(client)
    a_name, a = register(client)
    b_name, b = register(client)
    post = make_post(client, owner)
    first = comment(client, a, post["id"], f"@{b_name} first")
    second = comment(client, a, post["id"], "second")

    assert client.delete(f"/social/comments/{first['id']}", headers=a).status_code == 204
    assert social(client, b) == []
    assert len(social(client, owner, "COMMENT")) == 1

    assert client.delete(f"/social/comments/{second['id']}", headers=owner).status_code == 204
    assert social(client, owner) == []


def test_deleted_post_hides_comment_and_mention_notifications(client):
    owner_name, owner = register(client)
    a_name, a = register(client)
    post = make_post(client, owner, f"hey @{a_name}")
    comment(client, a, post["id"], "thanks")
    assert len(social(client, a)) == 1
    assert len(social(client, owner)) == 1
    before_owner, before_a = unread(client, owner), unread(client, a)

    assert client.delete(f"/social/posts/{post['id']}", headers=owner).status_code == 204
    assert social(client, a) == []
    assert social(client, owner) == []
    assert unread(client, owner) == before_owner - 1
    assert unread(client, a) == before_a - 1


def test_post_losing_visibility_hides_mention(client):
    owner_name, owner = register(client)
    friend_name, friend = register(client)
    follow(client, owner, friend_name)
    follow(client, friend, owner_name)
    make_post(client, owner, f"@{friend_name} hi", "FRIENDS")
    assert len(social(client, friend)) == 1
    assert client.delete(f"/users/me/following/{friend_name}", headers=owner).status_code in (
        200,
        204,
    )
    assert social(client, friend) == []


def test_hidden_comment_hides_its_notifications(client, db):
    from sqlalchemy import func

    from app.models.comments import PostComment

    owner_name, owner = register(client)
    _, a = register(client)
    b_name, b = register(client)
    post = make_post(client, owner)
    created = comment(client, a, post["id"], f"@{b_name} hi")
    assert len(social(client, b)) == 1
    assert len(social(client, owner)) == 1

    db.get(PostComment, uuid.UUID(created["id"])).hidden_at = func.now()
    db.commit()
    assert social(client, b) == []
    assert social(client, owner) == []
    assert unread(client, b) == 0


def test_mentions_exclude_later_deleted_users(client, db):
    author_name, author = register(client)
    gone_name, gone = register(client)
    stay_name, _ = register(client)
    post = make_post(client, author, f"@{gone_name} @{stay_name}")
    created = comment(client, author, post["id"], f"@{gone_name} @{stay_name}")
    assert post["mentions"] == [gone_name, stay_name]

    response = client.request(
        "DELETE", "/users/me", json={"current_password": "password123"}, headers=gone
    )
    assert response.status_code == 204
    detail = client.get(f"/social/posts/{post['id']}", headers=author).json()
    assert detail["mentions"] == [stay_name]
    items = client.get(f"/social/posts/{post['id']}/comments", headers=author).json()["items"]
    assert [item["mentions"] for item in items if item["id"] == created["id"]] == [[stay_name]]


def test_mentions_hidden_from_blocked_viewer(client):
    author_name, author = register(client)
    target_name, target = register(client)
    viewer_name, viewer = register(client)
    post = make_post(client, author, f"@{target_name} hey")
    assert client.post(f"/users/{target_name}/block", headers=viewer).status_code == 204
    assert client.get(f"/social/posts/{post['id']}", headers=viewer).json()["mentions"] == []
    assert client.get(f"/social/posts/{post['id']}").json()["mentions"] == [target_name]


def test_new_comment_realerts_owner(client, frozen_now):
    _, owner = register(client)
    _, a = register(client)
    post = make_post(client, owner)
    comment(client, a, post["id"], "one")
    item = social(client, owner, "COMMENT")[0]
    assert (
        client.patch(f"/notifications/{item['id']}", json={"read": True}, headers=owner).status_code
        == 204
    )
    assert social(client, owner, "COMMENT")[0]["read"] is True

    latest = comment(client, a, post["id"], "two")
    again = social(client, owner, "COMMENT")
    assert len(again) == 1
    assert again[0]["read"] is False
    assert again[0]["payload"]["comment_id"] == latest["id"]
    assert again[0]["created_at"] > item["created_at"]
