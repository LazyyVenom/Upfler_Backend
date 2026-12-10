import uuid


def register(client):
    suffix = uuid.uuid4().hex[:8]
    name = f"c{suffix}"
    response = client.post(
        "/auth/register",
        json={
            "email": f"{suffix}@example.com",
            "username": name,
            "first_name": "Com",
            "password": "password123",
        },
    )
    assert response.status_code == 201, response.text
    return name, {"Authorization": f"Bearer {response.json()['access_token']}"}


def make_post(client, headers, publishing_type="PUBLIC"):
    response = client.post(
        "/social/posts",
        json={"content": "hello", "publishing_type": publishing_type},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def follow(client, headers, username):
    assert client.put(f"/users/me/following/{username}", headers=headers).status_code == 200


def comment(client, headers, post_id, content="nice"):
    return client.post(
        f"/social/posts/{post_id}/comments", json={"content": content}, headers=headers
    )


def listed(client, post_id, headers=None):
    response = client.get(f"/social/posts/{post_id}/comments", headers=headers or {})
    assert response.status_code == 200, response.text
    return response.json()


def count_on_detail(client, post_id, headers=None):
    response = client.get(f"/social/posts/{post_id}", headers=headers or {})
    assert response.status_code == 200, response.text
    return response.json()["comments_count"]


def set_status(db, username, status):
    from app.models.users import AccountStatus, User

    user = db.query(User).filter(User.username == username).one()
    user.account_status = AccountStatus[status]
    db.commit()


def test_create_and_list_oldest_first_with_permissions(client):
    owner_name, owner = register(client)
    a_name, a = register(client)
    _, b = register(client)
    post_id = make_post(client, owner)

    first = comment(client, a, post_id, "  first  ")
    assert first.status_code == 201, first.text
    body = first.json()
    assert body["content"] == "first"
    assert body["post_id"] == post_id
    assert body["author"]["username"] == a_name
    assert body["can_delete"] is True
    assert body["mentions"] == []
    assert comment(client, owner, post_id, "second").status_code == 201

    data = listed(client, post_id, b)
    assert data["total"] == 2
    assert [item["content"] for item in data["items"]] == ["first", "second"]
    assert [item["author"]["username"] for item in data["items"]] == [a_name, owner_name]
    assert all(item["can_delete"] is False for item in data["items"])
    assert all(item["can_delete"] is True for item in listed(client, post_id, owner)["items"])
    assert [item["can_delete"] for item in listed(client, post_id, a)["items"]] == [True, False]
    assert all(item["can_delete"] is False for item in listed(client, post_id)["items"])


def test_content_validation(client):
    _, owner = register(client)
    post_id = make_post(client, owner)
    assert comment(client, owner, post_id, "").status_code == 422
    assert comment(client, owner, post_id, "   \n ").status_code == 422
    assert comment(client, owner, post_id, "x" * 2001).status_code == 422
    assert comment(client, owner, post_id, "x" * 2000).status_code == 201
    assert comment(client, owner, str(uuid.uuid4())).status_code == 404


def test_friends_post_comments_need_mutual_follow(client):
    owner_name, owner = register(client)
    friend_name, friend = register(client)
    _, fan = register(client)
    follow(client, owner, friend_name)
    follow(client, friend, owner_name)
    follow(client, fan, owner_name)
    post_id = make_post(client, owner, "FRIENDS")

    assert comment(client, fan, post_id).status_code == 404
    assert client.get(f"/social/posts/{post_id}/comments", headers=fan).status_code == 404
    assert comment(client, friend, post_id).status_code == 201
    assert listed(client, post_id, friend)["total"] == 1


def test_private_post_comments_only_for_owner(client):
    _, owner = register(client)
    _, other = register(client)
    post_id = make_post(client, owner, "PRIVATE")
    assert comment(client, other, post_id).status_code == 404
    assert comment(client, owner, post_id).status_code == 201


def test_logged_out_reads_public_only_and_cannot_post(client):
    _, owner = register(client)
    public_id = make_post(client, owner)
    friends_id = make_post(client, owner, "FRIENDS")
    comment(client, owner, public_id)

    assert listed(client, public_id)["total"] == 1
    assert client.get(f"/social/posts/{friends_id}/comments").status_code == 404
    assert client.post(
        f"/social/posts/{public_id}/comments", json={"content": "hey"}
    ).status_code == (401)


def test_blocked_commenters_hidden_both_ways(client):
    owner_name, owner = register(client)
    a_name, a = register(client)
    b_name, b = register(client)
    post_id = make_post(client, owner)
    comment(client, a, post_id, "from a")
    comment(client, b, post_id, "from b")

    assert client.post(f"/users/{b_name}/block", headers=a).status_code == 204

    assert [item["content"] for item in listed(client, post_id, a)["items"]] == ["from a"]
    assert [item["content"] for item in listed(client, post_id, b)["items"]] == ["from b"]
    assert count_on_detail(client, post_id, a) == 1
    assert count_on_detail(client, post_id, b) == 1
    assert count_on_detail(client, post_id, owner) == 2
    assert count_on_detail(client, post_id) == 2


def test_blocked_post_author_blocks_commenting(client):
    owner_name, owner = register(client)
    _, a = register(client)
    post_id = make_post(client, owner)
    client.post(f"/users/{owner_name}/block", headers=a)
    assert comment(client, a, post_id).status_code == 404


def test_hidden_and_inactive_commenters_absent(client, db):
    from sqlalchemy import func

    from app.models.comments import PostComment

    _, owner = register(client)
    a_name, a = register(client)
    _, b = register(client)
    _, c = register(client)
    post_id = make_post(client, owner)
    comment(client, a, post_id, "suspended soon")
    hidden_id = comment(client, b, post_id, "hidden soon").json()["id"]
    comment(client, c, post_id, "stays")

    set_status(db, a_name, "SUSPENDED")
    db.get(PostComment, uuid.UUID(hidden_id)).hidden_at = func.now()
    db.commit()

    data = listed(client, post_id, owner)
    assert [item["content"] for item in data["items"]] == ["stays"]
    assert data["total"] == 1
    assert count_on_detail(client, post_id, owner) == 1


def test_deleted_account_comments_removed(client, db):
    c_name, c = register(client)
    _, owner = register(client)
    post_id = make_post(client, owner)
    comment(client, c, post_id)
    response = client.request(
        "DELETE", "/users/me", json={"current_password": "password123"}, headers=c
    )
    assert response.status_code == 204, response.text
    assert listed(client, post_id, owner)["total"] == 0
    assert count_on_detail(client, post_id, owner) == 0


def test_delete_permissions(client, db):
    from app.models.comments import PostComment

    _, owner = register(client)
    _, a = register(client)
    _, third = register(client)
    post_id = make_post(client, owner)
    by_a = comment(client, a, post_id, "one").json()["id"]
    by_a_again = comment(client, a, post_id, "two").json()["id"]

    assert client.delete(f"/social/comments/{by_a}", headers=third).status_code == 404
    assert client.delete(f"/social/comments/{by_a}").status_code == 401
    assert client.delete(f"/social/comments/{by_a}", headers=a).status_code == 204
    assert client.delete(f"/social/comments/{by_a_again}", headers=owner).status_code == 204
    assert client.delete(f"/social/comments/{by_a}", headers=a).status_code == 404
    assert db.query(PostComment).filter(PostComment.post_id == uuid.UUID(post_id)).count() == 0


def test_comments_count_on_feed_and_detail_and_pagination(client):
    _, owner = register(client)
    _, a = register(client)
    post_id = make_post(client, owner)
    other_id = make_post(client, owner)
    for index in range(3):
        comment(client, a, post_id, f"c{index}")

    assert count_on_detail(client, post_id, a) == 3
    feed = client.get("/social/feed?size=100", headers=a).json()["items"]
    counts = {item["id"]: item["comments_count"] for item in feed}
    assert counts[post_id] == 3
    assert counts[other_id] == 0
    assert all(item["mentions"] == [] for item in feed if item["id"] in (post_id, other_id))

    page = client.get(f"/social/posts/{post_id}/comments?page=2&size=2", headers=a).json()
    assert page["total"] == 3
    assert [item["content"] for item in page["items"]] == ["c2"]
    assert client.get(f"/social/posts/{post_id}/comments?size=101").status_code == 422


def test_comments_on_deleted_post_are_404(client):
    _, owner = register(client)
    _, a = register(client)
    post_id = make_post(client, owner)
    comment_id = comment(client, a, post_id).json()["id"]
    assert client.delete(f"/social/posts/{post_id}", headers=owner).status_code == 204
    assert client.get(f"/social/posts/{post_id}/comments", headers=a).status_code == 404
    assert comment(client, a, post_id).status_code == 404
    assert client.delete(f"/social/comments/{comment_id}", headers=a).status_code == 204


def test_post_author_block_hides_comments_for_everyone(client):
    owner_name, owner = register(client)
    a_name, a = register(client)
    b_name, b = register(client)
    _, third = register(client)
    post_id = make_post(client, owner)
    comment(client, a, post_id, "from a")
    comment(client, b, post_id, "from b")
    comment(client, third, post_id, "from third")
    assert count_on_detail(client, post_id) == 3

    assert client.post(f"/users/{a_name}/block", headers=owner).status_code == 204
    assert client.post(f"/users/{owner_name}/block", headers=b).status_code == 204

    for headers in (third, None):
        contents = [item["content"] for item in listed(client, post_id, headers)["items"]]
        assert contents == ["from third"]
        assert count_on_detail(client, post_id, headers) == 1
    feed = client.get("/social/feed?size=100", headers=third).json()["items"]
    assert next(item for item in feed if item["id"] == post_id)["comments_count"] == 1
