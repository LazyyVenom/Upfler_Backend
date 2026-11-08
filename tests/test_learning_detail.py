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


def test_private_learning_on_public_post_is_visible(client):
    _, owner = register(client)
    _, stranger = register(client)
    learning = make_learning(client, owner, "PRIVATE")
    make_post(
        client,
        owner,
        "PUBLIC",
        attachments=[{"attachment_type": "LEARNING", "learning_id": learning["id"]}],
    )
    assert get_learning(client, learning["id"], stranger).status_code == 200
    assert get_learning(client, learning["id"]).status_code == 200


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
