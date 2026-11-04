import threading
import uuid

from _clock import utc_today
from sqlalchemy import event


def register(client):
    suffix = uuid.uuid4().hex[:8]
    response = client.post(
        "/auth/register",
        json={
            "email": f"{suffix}@example.com",
            "username": f"p{suffix}",
            "first_name": "Post",
            "password": "password123",
        },
    )
    assert response.status_code == 201, response.text
    return f"p{suffix}", {"Authorization": f"Bearer {response.json()['access_token']}"}


def make_post(client, headers, publishing_type="PUBLIC", **extra):
    response = client.post(
        "/social/posts",
        json={"content": "hello", "publishing_type": publishing_type, **extra},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def follow(client, headers, username):
    assert client.put(f"/users/me/following/{username}", headers=headers).status_code == 200


def set_status(db, username, status):
    from app.models.users import AccountStatus, User

    user = db.query(User).filter(User.username == username).one()
    user.account_status = AccountStatus[status]
    db.commit()


def feed_ids(client, headers=None, filter_type="all"):
    response = client.get(f"/social/feed?filter={filter_type}&size=100", headers=headers or {})
    assert response.status_code == 200, response.text
    return {item["id"] for item in response.json()["items"]}


def test_friends_post_hidden_from_anonymous_and_one_way_follower(client):
    owner_name, owner = register(client)
    friend_name, friend = register(client)
    _, fan = register(client)
    follow(client, owner, friend_name)
    follow(client, friend, owner_name)
    follow(client, fan, owner_name)
    post_id = make_post(client, owner, "FRIENDS")

    assert client.get(f"/social/posts/{post_id}").status_code == 404
    assert client.get(f"/social/posts/{post_id}", headers=fan).status_code == 404
    assert client.get(f"/social/posts/{post_id}", headers=friend).status_code == 200
    assert client.get(f"/social/posts/{post_id}", headers=owner).status_code == 200

    assert post_id not in feed_ids(client, fan, "following")
    assert post_id not in feed_ids(client, fan, "all")
    assert post_id in feed_ids(client, friend, "following")
    assert post_id in feed_ids(client, friend, "all")
    assert post_id not in feed_ids(client, None, "all")


def test_private_post_returns_404_to_others(client):
    _, owner = register(client)
    _, other = register(client)
    post_id = make_post(client, owner, "PRIVATE")
    assert client.get(f"/social/posts/{post_id}", headers=other).status_code == 404
    assert client.delete(f"/social/posts/{post_id}", headers=other).status_code == 404


def test_cannot_react_to_invisible_posts(client, db):
    from app.models.notifications import Notification
    from app.models.posts import PostReaction

    owner_name, owner = register(client)
    _, fan = register(client)
    follow(client, fan, owner_name)
    for kind in ("PRIVATE", "FRIENDS"):
        post_id = make_post(client, owner, kind)
        response = client.post(
            f"/social/posts/{post_id}/react", json={"reaction_type": "FIRE"}, headers=fan
        )
        assert response.status_code == 404
        assert db.query(PostReaction).filter(PostReaction.post_id == post_id).count() == 0
        assert db.query(Notification).filter(Notification.entity_key == post_id).count() == 0


def test_suspended_author_hidden_from_feed_and_post(client, db):
    name, author = register(client)
    _, viewer = register(client)
    post_id = make_post(client, author)
    assert post_id in feed_ids(client, viewer)
    set_status(db, name, "SUSPENDED")
    assert post_id not in feed_ids(client, viewer)
    assert post_id not in feed_ids(client, None)
    assert client.get(f"/social/posts/{post_id}", headers=viewer).status_code == 404
    assert (
        client.post(
            f"/social/posts/{post_id}/react", json={"reaction_type": "FIRE"}, headers=viewer
        ).status_code
        == 404
    )


def test_unknown_feed_filter_is_422(client):
    assert client.get("/social/feed?filter=garbage").status_code == 422


def test_attachment_ids_must_exist_and_be_owned(client, auth_headers):
    _, other = register(client)
    goal = client.post(
        "/goals", json={"title": "Goal", "publishing_type": "PRIVATE"}, headers=other
    )
    assert goal.status_code in (200, 201), goal.text
    task = client.post("/tasks", json={"title": "Task"}, headers=other)
    assert task.status_code in (200, 201), task.text
    learning = client.post("/learnings", json={"title": "L", "takeaway": "K"}, headers=other)
    foreign = [
        {"attachment_type": "GOAL", "goal_id": goal.json()["id"]},
        {"attachment_type": "TASK", "task_id": task.json()["id"]},
        {"attachment_type": "LEARNING", "learning_id": learning.json()["id"]},
    ]
    missing = [
        {"attachment_type": "GOAL", "goal_id": str(uuid.uuid4())},
        {"attachment_type": "TASK", "task_id": str(uuid.uuid4())},
        {"attachment_type": "LEARNING", "learning_id": str(uuid.uuid4())},
    ]
    malformed = [
        {"attachment_type": "TASK"},
        {"attachment_type": "TASK", "task_id": task.json()["id"], "goal_id": goal.json()["id"]},
    ]
    for attachment in foreign + missing + malformed:
        response = client.post(
            "/social/posts",
            json={"content": "x", "attachments": [attachment]},
            headers=auth_headers,
        )
        assert response.status_code == 422, (attachment, response.text)


def test_attachment_snapshot_is_built_server_side(client, auth_headers):
    task = client.post("/tasks", json={"title": "Real task"}, headers=auth_headers).json()
    response = client.post(
        "/social/posts",
        json={
            "content": "x",
            "attachments": [
                {
                    "attachment_type": "TASK",
                    "task_id": task["id"],
                    "snapshot_data": {"title": "Forged", "completed": True},
                }
            ],
        },
        headers=auth_headers,
    )
    assert response.status_code == 201, response.text
    snapshot = response.json()["attachments"][0]["snapshot_data"]
    assert snapshot["title"] == "Real task"
    assert snapshot["completed"] is False


def test_habit_log_snapshot_is_built_server_side(client, auth_headers, habit):
    log = client.post(
        "/habits/logs",
        json={
            "template_id": habit,
            "value": 2.0,
            "mode": "SET",
            "date": utc_today().isoformat(),
        },
        headers=auth_headers,
    ).json()
    response = client.post(
        "/social/posts",
        json={
            "content": "x",
            "attachments": [
                {
                    "attachment_type": "HABIT_LOG",
                    "habit_log_id": log["id"],
                    "snapshot_data": {"logged_value": 999},
                }
            ],
        },
        headers=auth_headers,
    )
    assert response.status_code == 201, response.text
    snapshot = response.json()["attachments"][0]["snapshot_data"]
    assert snapshot["logged_value"] == 2.0
    assert snapshot["habit_name"] == "Run"


def test_new_learning_attachment_awards_like_learning_route(client, auth_headers, db):
    from app.models.rewards import RewardEvent

    response = client.post(
        "/social/posts",
        json={
            "content": "x",
            "attachments": [
                {"attachment_type": "LEARNING", "new_learning": {"title": "T", "takeaway": "K"}}
            ],
        },
        headers=auth_headers,
    )
    assert response.status_code == 201, response.text
    learning_id = response.json()["attachments"][0]["learning_id"]
    assert (
        db.query(RewardEvent)
        .filter(RewardEvent.source_type == "LEARNING_CREATE", RewardEvent.source_id == learning_id)
        .count()
        == 1
    )


def test_post_and_learning_length_limits(client, auth_headers):
    assert (
        client.post("/social/posts", json={"content": ""}, headers=auth_headers).status_code == 422
    )
    assert (
        client.post(
            "/social/posts", json={"content": "x" * 10_001}, headers=auth_headers
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/learnings", json={"title": "", "takeaway": "k"}, headers=auth_headers
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/learnings",
            json={"title": "t", "takeaway": "k", "category": "c" * 101},
            headers=auth_headers,
        ).status_code
        == 422
    )


def test_delete_post_soft_deletes_and_clears_notifications(client, db):
    from app.models.notifications import Notification
    from app.models.posts import Post

    _, owner = register(client)
    _, fan = register(client)
    post_id = make_post(client, owner)
    client.post(f"/social/posts/{post_id}/react", json={"reaction_type": "FIRE"}, headers=fan)
    assert db.query(Notification).filter(Notification.entity_key == post_id).count() == 1

    assert client.delete(f"/social/posts/{post_id}", headers=owner).status_code == 204
    db.expire_all()
    assert db.query(Post).filter(Post.id == post_id).one().deleted_at is not None
    assert db.query(Notification).filter(Notification.entity_key == post_id).count() == 0
    assert client.get(f"/social/posts/{post_id}", headers=owner).status_code == 404


def test_delete_learning_soft_deletes(client, auth_headers, db):
    from app.models.learnings import Learning

    learning_id = client.post(
        "/learnings", json={"title": "t", "takeaway": "k"}, headers=auth_headers
    ).json()["id"]
    assert client.delete(f"/learnings/{learning_id}", headers=auth_headers).status_code == 204
    assert db.query(Learning).filter(Learning.id == learning_id).one().deleted_at is not None
    assert client.get("/learnings", headers=auth_headers).json()["total"] == 0


def test_feed_query_count_does_not_grow_with_posts(client, app):
    from app.db.database import engine

    _, author = register(client)
    _, viewer = register(client)
    statements = []

    def count(*_args):
        statements.append(1)

    def measure():
        statements.clear()
        event.listen(engine, "before_cursor_execute", count)
        try:
            response = client.get("/social/feed?filter=my_logs&size=100", headers=author)
        finally:
            event.remove(engine, "before_cursor_execute", count)
        assert response.status_code == 200
        return len(statements)

    make_post(client, author)
    client.post(
        f"/social/posts/{make_post(client, author)}/react",
        json={"reaction_type": "FIRE"},
        headers=viewer,
    )
    few = measure()
    for _ in range(8):
        make_post(client, author)
    assert measure() == few


def test_concurrent_first_reactions_do_not_500(client):
    _, owner = register(client)
    _, fan = register(client)
    post_id = make_post(client, owner)
    results = []
    barrier = threading.Barrier(6)

    def react():
        barrier.wait()
        results.append(
            client.post(
                f"/social/posts/{post_id}/react", json={"reaction_type": "FIRE"}, headers=fan
            ).status_code
        )

    threads = [threading.Thread(target=react) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results == [200] * 6


def test_concurrent_duplicate_interest_returns_409_not_500(client, auth_headers, habit_fixtures):
    category_id = habit_fixtures["category"].id
    results = []
    barrier = threading.Barrier(6)

    def add():
        barrier.wait()
        results.append(
            client.post(f"/users/interests/{category_id}", headers=auth_headers).status_code
        )

    threads = [threading.Thread(target=add) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(results) == [201] + [409] * 5


def test_follow_lists_hide_suspended_users_and_trim_names(client, db):
    name, me = register(client)
    suspended_name, suspended = register(client)
    _, active = register(client)
    follow(client, suspended, name)
    follow(client, active, name)
    follow(client, me, suspended_name)
    set_status(db, suspended_name, "SUSPENDED")

    followers = client.get(f"/users/{name}/followers", headers=me).json()["items"]
    assert [item["name"] for item in followers] == ["Post"]
    assert client.get(f"/users/{name}/following", headers=me).json()["items"] == []


def user_posts(client, username, headers=None, **params):
    response = client.get(f"/social/users/{username}/posts", params=params, headers=headers or {})
    assert response.status_code == 200, response.text
    return response.json()


def test_user_posts_visibility_per_viewer(client):
    author_name, author = register(client)
    friend_name, friend = register(client)
    _, stranger = register(client)
    follow(client, author, friend_name)
    follow(client, friend, author_name)
    public_id = make_post(client, author, "PUBLIC")
    friends_id = make_post(client, author, "FRIENDS")
    private_id = make_post(client, author, "PRIVATE")
    other_id = make_post(client, stranger, "PUBLIC")

    def ids(headers=None):
        return {item["id"] for item in user_posts(client, author_name, headers)["items"]}

    assert ids() == {public_id}
    assert ids(stranger) == {public_id}
    assert ids(friend) == {public_id, friends_id}
    assert ids(author) == {public_id, friends_id, private_id}
    assert other_id not in ids(author)


def test_user_posts_exclude_pagination_and_shape(client):
    name, headers = register(client)
    created = [make_post(client, headers, "PUBLIC") for _ in range(4)]

    page = user_posts(client, name, headers, size=2, page=1)
    assert page["total"] == 4
    assert [item["id"] for item in page["items"]] == created[::-1][:2]
    item = page["items"][0]
    assert {"reactions", "user_reactions", "is_bookmarked", "author", "attachments"} <= set(item)
    assert item["author"]["username"] == name

    second = user_posts(client, name, headers, size=2, page=2)
    assert [i["id"] for i in second["items"]] == created[::-1][2:]

    excluded = user_posts(client, name, exclude_post_id=created[3])
    assert excluded["total"] == 3
    assert created[3] not in {i["id"] for i in excluded["items"]}


def test_user_posts_hides_deleted_posts_and_404s_for_missing_users(client, db):
    name, headers = register(client)
    keep = make_post(client, headers)
    gone = make_post(client, headers)
    assert client.delete(f"/social/posts/{gone}", headers=headers).status_code == 204
    assert [i["id"] for i in user_posts(client, name)["items"]] == [keep]

    assert client.get("/social/users/nobody-here/posts").status_code == 404
    set_status(db, name, "DELETED")
    assert client.get(f"/social/users/{name}/posts").status_code == 404


def test_habit_log_snapshot_uses_effective_streak(client, auth_headers, habit, db):
    import datetime

    from app.models.habits.user_habits import UserHabit

    log = client.post(
        "/habits/logs",
        json={"template_id": habit, "value": 2.0, "mode": "SET", "date": utc_today().isoformat()},
        headers=auth_headers,
    ).json()
    db.query(UserHabit).filter(UserHabit.template_id == habit).update(
        {
            "current_streak_count": 12,
            "last_completed_period": utc_today() - datetime.timedelta(days=10),
        }
    )
    db.commit()
    response = client.post(
        "/social/posts",
        json={
            "content": "x",
            "attachments": [{"attachment_type": "HABIT_LOG", "habit_log_id": log["id"]}],
        },
        headers=auth_headers,
    )
    assert response.status_code == 201, response.text
    assert response.json()["attachments"][0]["snapshot_data"]["streak_days"] == 0


def search_ids(client, q, headers=None):
    response = client.get("/social/feed", params={"q": q, "size": 100}, headers=headers or {})
    assert response.status_code == 200, response.text
    return {item["id"] for item in response.json()["items"]}


def test_feed_search_matches_title_and_content_case_insensitively(client):
    _, author = register(client)
    token = uuid.uuid4().hex
    by_title = make_post(client, author, title=f"Marathon-{token}", content="x")
    by_content = make_post(client, author, content=f"Training for a MARATHON-{token} soon")
    make_post(client, author, content="unrelated")
    assert search_ids(client, f"marathon-{token}") == {by_title, by_content}
    assert search_ids(client, f"  MARATHON-{token}  ") == {by_title, by_content}


def test_feed_search_no_match_is_empty(client):
    _, author = register(client)
    make_post(client, author, content="hello")
    assert search_ids(client, uuid.uuid4().hex) == set()


def test_feed_search_blank_query_returns_regular_feed(client):
    _, author = register(client)
    post_id = make_post(client, author)
    assert post_id in search_ids(client, "   ")


def test_feed_search_never_returns_private_posts_of_others(client):
    _, owner = register(client)
    _, viewer = register(client)
    token = uuid.uuid4().hex
    private_id = make_post(client, owner, "PRIVATE", content=f"secret {token}")
    public_id = make_post(client, owner, content=f"open {token}")
    assert search_ids(client, token, viewer) == {public_id}
    assert search_ids(client, token) == {public_id}
    assert search_ids(client, token, owner) == {public_id, private_id}


def test_feed_search_treats_wildcards_literally(client):
    _, author = register(client)
    token = uuid.uuid4().hex[:8]
    literal = make_post(client, author, content=f"{token} 100% done_now")
    make_post(client, author, content=f"{token} 100 percent doneXnow")
    assert search_ids(client, f"{token} 100%") == {literal}
    assert search_ids(client, "done_now") == {literal}
    assert search_ids(client, "%") >= {literal}
    assert search_ids(client, f"{token}%done") == set()
