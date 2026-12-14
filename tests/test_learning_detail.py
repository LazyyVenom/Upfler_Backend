import uuid

from test_profile_visibility import make_learning
from test_social_posts import follow, make_post, register


def get_learning(client, learning_id, headers=None):
    return client.get(f"/learnings/{learning_id}", headers=headers or {})


def test_owner_sees_private_with_author_and_is_owner(client):
    name, owner = register(client)
    learning = make_learning(client, owner, "PRIVATE")
    response = get_learning(client, learning["id"], owner)
    assert response.status_code == 200
    body = response.json()
    assert body["is_owner"] is True
    assert body["author"]["username"] == name
    assert body["title"] == learning["title"]
    assert {"level", "tier_name", "avatar_url", "name"} <= set(body["author"])


def test_stranger_gets_404_on_private(client):
    _, owner = register(client)
    _, stranger = register(client)
    learning = make_learning(client, owner, "PRIVATE")
    assert get_learning(client, learning["id"], stranger).status_code == 404
    assert get_learning(client, learning["id"]).status_code == 404


def test_public_visible_to_anyone(client):
    _, owner = register(client)
    _, stranger = register(client)
    learning = make_learning(client, owner, "PUBLIC")
    anon = get_learning(client, learning["id"])
    assert anon.status_code == 200
    assert anon.json()["is_owner"] is False
    assert get_learning(client, learning["id"], stranger).status_code == 200


def test_friends_visibility(client):
    owner_name, owner = register(client)
    friend_name, friend = register(client)
    _, other = register(client)
    learning = make_learning(client, owner, "FRIENDS")
    follow(client, friend, owner_name)
    assert get_learning(client, learning["id"], friend).status_code == 404
    follow(client, owner, friend_name)
    assert get_learning(client, learning["id"], friend).status_code == 200
    assert get_learning(client, learning["id"], other).status_code == 404
    assert get_learning(client, learning["id"]).status_code == 404


def test_deleted_and_unknown_404(client):
    _, owner = register(client)
    learning = make_learning(client, owner, "PUBLIC")
    assert client.delete(f"/learnings/{learning['id']}", headers=owner).status_code == 204
    assert get_learning(client, learning["id"], owner).status_code == 404
    assert get_learning(client, uuid.uuid4(), owner).status_code == 404


def test_private_learning_cannot_be_attached_to_a_wider_post(client):
    _, owner = register(client)
    private = make_learning(client, owner, "PRIVATE")
    friends = make_learning(client, owner, "FRIENDS")
    for learning, kind in ((private, "PUBLIC"), (private, "FRIENDS"), (friends, "PUBLIC")):
        response = client.post(
            "/social/posts",
            json={
                "content": "sharing",
                "publishing_type": kind,
                "attachments": [{"attachment_type": "LEARNING", "learning_id": learning["id"]}],
            },
            headers=owner,
        )
        assert response.status_code == 422
        assert "more private than the post" in response.json()["detail"]
    make_post(
        client,
        owner,
        "FRIENDS",
        attachments=[{"attachment_type": "LEARNING", "learning_id": friends["id"]}],
    )


def _learning_attachment(client, post_id, headers=None):
    post = client.get(f"/social/posts/{post_id}", headers=headers or {}).json()
    return post["attachments"][0]


UNAVAILABLE = {"title": None, "takeaway": None, "category": None, "unavailable": True}


def test_learning_made_private_after_sharing_is_hidden_everywhere(client, db):
    from app.models.posts import PostAttachment

    _, owner = register(client)
    _, stranger = register(client)
    learning = make_learning(client, owner, "PUBLIC")
    post_id = make_post(
        client,
        owner,
        "PUBLIC",
        attachments=[{"attachment_type": "LEARNING", "learning_id": learning["id"]}],
    )
    assert _learning_attachment(client, post_id)["snapshot_data"]["title"] == learning["title"]

    response = client.patch(
        f"/learnings/{learning['id']}", json={"publishing_type": "PRIVATE"}, headers=owner
    )
    assert response.status_code == 200
    assert get_learning(client, learning["id"], stranger).status_code == 404
    assert get_learning(client, learning["id"]).status_code == 404
    assert get_learning(client, learning["id"], owner).status_code == 200
    assert client.get(f"/seo/render/l/{learning['id']}").status_code == 404
    for headers in (None, stranger, owner):
        attachment = _learning_attachment(client, post_id, headers)
        assert attachment["snapshot_data"] == UNAVAILABLE
        assert attachment["learning_id"] is None
    stored = db.query(PostAttachment).filter(PostAttachment.post_id == uuid.UUID(post_id)).one()
    assert stored.snapshot_data == UNAVAILABLE

    client.patch(
        f"/learnings/{learning['id']}",
        json={"publishing_type": "PUBLIC", "title": "Renamed"},
        headers=owner,
    )
    restored = _learning_attachment(client, post_id)
    assert restored["learning_id"] == learning["id"]
    assert restored["snapshot_data"]["title"] == "Renamed"


def test_deleted_learning_is_stripped_from_posts(client, db):
    from app.models.posts import PostAttachment

    _, owner = register(client)
    learning = make_learning(client, owner, "PUBLIC")
    post_id = make_post(
        client,
        owner,
        "PUBLIC",
        attachments=[{"attachment_type": "LEARNING", "learning_id": learning["id"]}],
    )
    assert client.delete(f"/learnings/{learning['id']}", headers=owner).status_code == 204
    assert get_learning(client, learning["id"]).status_code == 404
    assert client.get(f"/seo/render/l/{learning['id']}").status_code == 404
    attachment = _learning_attachment(client, post_id)
    assert attachment["snapshot_data"] == UNAVAILABLE
    assert attachment["learning_id"] is None
    stored = db.query(PostAttachment).filter(PostAttachment.post_id == uuid.UUID(post_id)).one()
    assert stored.snapshot_data == UNAVAILABLE


def test_stale_snapshot_is_masked_at_read_time(client, db):
    from app.models.enums import PublishingType
    from app.models.learnings import Learning

    _, owner = register(client)
    learning = make_learning(client, owner, "PUBLIC")
    post_id = make_post(
        client,
        owner,
        "PUBLIC",
        attachments=[{"attachment_type": "LEARNING", "learning_id": learning["id"]}],
    )
    db.query(Learning).filter(Learning.id == uuid.UUID(learning["id"])).update(
        {Learning.publishing_type: PublishingType.FRIENDS}
    )
    db.commit()
    attachment = _learning_attachment(client, post_id)
    assert attachment["snapshot_data"] == UNAVAILABLE
    assert attachment["learning_id"] is None


def test_private_learning_on_private_post_is_hidden(client):
    _, owner = register(client)
    _, stranger = register(client)
    learning = make_learning(client, owner, "PRIVATE")
    make_post(
        client,
        owner,
        "PRIVATE",
        attachments=[{"attachment_type": "LEARNING", "learning_id": learning["id"]}],
    )
    assert get_learning(client, learning["id"], stranger).status_code == 404
    assert get_learning(client, learning["id"]).status_code == 404
    assert get_learning(client, learning["id"], owner).status_code == 200


def test_new_learning_inherits_post_publishing_type(client):
    _, owner = register(client)
    for kind in ("PUBLIC", "FRIENDS", "PRIVATE"):
        post_id = make_post(
            client,
            owner,
            kind,
            attachments=[
                {"attachment_type": "LEARNING", "new_learning": {"title": "T", "takeaway": "K"}}
            ],
        )
        post = client.get(f"/social/posts/{post_id}", headers=owner).json()
        learning_id = post["attachments"][0]["learning_id"]
        detail = get_learning(client, learning_id, owner).json()
        assert detail["publishing_type"] == kind
    public_id = client.get("/learnings", headers=owner).json()["items"]
    assert {item["publishing_type"] for item in public_id} == {"PUBLIC", "FRIENDS", "PRIVATE"}
