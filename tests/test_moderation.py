import uuid
from unittest.mock import MagicMock

import pytest


def register(client):
    suffix = uuid.uuid4().hex[:8]
    name = f"m{suffix}"
    response = client.post(
        "/auth/register",
        json={
            "email": f"{suffix}@example.com",
            "username": name,
            "first_name": "Mod",
            "password": "password123",
        },
    )
    assert response.status_code == 201, response.text
    return name, {"Authorization": f"Bearer {response.json()['access_token']}"}


def make_post(client, headers, publishing_type="PUBLIC"):
    response = client.post(
        "/social/posts",
        json={"content": "hello world", "publishing_type": publishing_type},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def seasoned(client, db):
    from datetime import UTC, datetime, timedelta

    from app.models.users import User

    name, headers = register(client)
    make_post(client, headers)
    db.query(User).filter(User.username == name).update(
        {User.created_at: datetime.now(UTC) - timedelta(days=4)}
    )
    db.commit()
    return headers


def feed_ids(client, headers, filter_type="all"):
    response = client.get(f"/social/feed?filter={filter_type}&size=100", headers=headers)
    assert response.status_code == 200, response.text
    return {item["id"] for item in response.json()["items"]}


def block(client, headers, username):
    return client.post(f"/users/{username}/block", headers=headers)


def report_post(client, headers, post_id, reason="SPAM", details=None):
    body = {"reason": reason}
    if details is not None:
        body["details"] = details
    return client.post(f"/social/posts/{post_id}/report", json=body, headers=headers)


def make_admin(db, username):
    from app.models.users import AccountType, User

    user = db.query(User).filter(User.username == username).one()
    user.account_type = AccountType.ADMIN
    db.commit()


@pytest.fixture()
def posthog(monkeypatch):
    from app.core.observability import observability

    mock = MagicMock()
    monkeypatch.setattr(observability, "_client", mock)
    return mock


def reported_events(mock):
    return [c for c in mock.capture.call_args_list if c.args and c.args[0] == "content_reported"]


@pytest.fixture()
def admin(client, db):
    name, headers = register(client)
    make_admin(db, name)
    return headers


def test_block_hides_posts_from_both_sides_and_unblock_restores(client):
    a_name, a = register(client)
    b_name, b = register(client)
    a_post = make_post(client, a)
    b_post = make_post(client, b)

    assert block(client, a, b_name).status_code == 204

    assert b_post not in feed_ids(client, a)
    assert a_post not in feed_ids(client, b)
    assert client.get(f"/social/posts/{b_post}", headers=a).status_code == 404
    assert client.get(f"/social/posts/{a_post}", headers=b).status_code == 404
    assert client.get(f"/social/users/{b_name}/posts", headers=a).status_code == 404
    assert client.get(f"/social/posts/{b_post}").status_code == 200

    assert client.delete(f"/users/{b_name}/block", headers=a).status_code == 204
    assert b_post in feed_ids(client, a)
    assert client.get(f"/social/posts/{b_post}", headers=a).status_code == 200


def test_block_is_idempotent_and_listed(client):
    _, a = register(client)
    b_name, _ = register(client)
    assert block(client, a, b_name).status_code == 204
    assert block(client, a, b_name).status_code == 204
    items = client.get("/users/me/blocks", headers=a).json()["items"]
    assert [item["username"] for item in items] == [b_name]
    assert items[0]["name"] == "Mod"
    assert items[0]["blocked_at"]


def test_block_and_unblock_emit_once(client, posthog):
    from app.core.security import decode_access_token

    _, a = register(client)
    b_name, _ = register(client)
    for _ in range(2):
        block(client, a, b_name)
    for _ in range(2):
        client.delete(f"/users/{b_name}/block", headers=a)
    calls = [
        c
        for c in posthog.capture.call_args_list
        if c.args and c.args[0] in {"user_blocked", "user_unblocked"}
    ]
    assert [c.args[0] for c in calls] == ["user_blocked", "user_unblocked"]
    blocker = decode_access_token(a["Authorization"].split(" ", 1)[1])["sub"]
    assert {c.kwargs["distinct_id"] for c in calls} == {blocker}
    assert all(c.kwargs["properties"]["target_type"] == "user" for c in calls)


def test_cannot_block_self_or_unknown(client):
    a_name, a = register(client)
    assert block(client, a, a_name).status_code == 400
    assert block(client, a, "nobody_here_x").status_code == 404
    assert client.post(f"/users/{a_name}/block").status_code == 401


def test_block_unfollows_both_ways_and_prevents_refollow(client):
    a_name, a = register(client)
    b_name, b = register(client)
    assert client.put(f"/users/me/following/{b_name}", headers=a).status_code == 200
    assert client.put(f"/users/me/following/{a_name}", headers=b).status_code == 200

    block(client, a, b_name)

    assert client.get(f"/users/profile/{a_name}", headers=a).json()["following"] == 0
    assert client.get(f"/users/profile/{a_name}", headers=a).json()["followers"] == 0
    assert client.put(f"/users/me/following/{b_name}", headers=a).status_code == 404
    assert client.put(f"/users/me/following/{a_name}", headers=b).status_code == 404


def test_blocked_profile_is_404_for_both_sides(client):
    a_name, a = register(client)
    b_name, b = register(client)
    block(client, a, b_name)
    assert client.get(f"/users/profile/{b_name}", headers=a).status_code == 404
    assert client.get(f"/users/profile/{a_name}", headers=b).status_code == 404
    assert client.get(f"/users/{b_name}/followers", headers=a).status_code == 404
    assert client.get(f"/users/{a_name}/following", headers=b).status_code == 404
    assert client.get(f"/users/profile/{b_name}").status_code == 200


def test_blocked_users_excluded_from_search_suggestions_and_follow_lists(client):
    a_name, a = register(client)
    b_name, b = register(client)
    c_name, c = register(client)
    client.put(f"/users/me/following/{c_name}", headers=b)
    block(client, a, b_name)

    search = client.get(f"/users?query={b_name}", headers=a).json()["items"]
    assert search == []
    suggested = client.get("/users/suggested?size=100", headers=a).json()["items"]
    assert b_name not in {item["username"] for item in suggested}
    followers = client.get(f"/users/{c_name}/followers", headers=a).json()["items"]
    assert b_name not in {item["username"] for item in followers}
    assert client.get(f"/users?query={a_name}", headers=b).json()["items"] == []


def test_blocked_reactions_not_counted_for_blocker(client):
    _, a = register(client)
    b_name, b = register(client)
    _, owner = register(client)
    post_id = make_post(client, owner)
    client.post(f"/social/posts/{post_id}/react", json={"reaction_type": "FIRE"}, headers=b)

    assert client.get(f"/social/posts/{post_id}", headers=a).json()["reactions"]["fire"] == 1
    block(client, a, b_name)
    assert client.get(f"/social/posts/{post_id}", headers=a).json()["reactions"]["fire"] == 0
    assert client.get(f"/social/posts/{post_id}", headers=owner).json()["reactions"]["fire"] == 1


def test_blocked_users_notifications_hidden_and_not_created(client):
    a_name, a = register(client)
    b_name, b = register(client)
    client.put(f"/users/me/following/{a_name}", headers=b)
    assert client.get("/notifications/unread-count", headers=a).json()["count"] == 1

    block(client, a, b_name)
    assert client.get("/notifications/unread-count", headers=a).json()["count"] == 0
    assert client.get("/notifications", headers=a).json()["items"] == []

    client.delete(f"/users/{b_name}/block", headers=a)
    post_id = make_post(client, a)
    block(client, a, b_name)
    assert (
        client.post(
            f"/social/posts/{post_id}/react", json={"reaction_type": "FIRE"}, headers=b
        ).status_code
        == 404
    )
    client.delete(f"/users/{b_name}/block", headers=a)
    kinds = {item["type"] for item in client.get("/notifications", headers=a).json()["items"]}
    assert "REACTION" not in kinds


def test_blocked_users_excluded_from_leaderboard(client):
    a_name, a = register(client)
    b_name, b = register(client)
    task = client.post("/tasks", json={"title": "t"}, headers=b).json()
    client.patch(f"/tasks/{task['id']}", json={"completed": True}, headers=b)

    def names(headers):
        body = client.get("/leaderboards?category=XP&period=ALL&size=100", headers=headers).json()
        return {row["username"] for row in body["items"]}

    assert b_name in names(a)
    block(client, a, b_name)
    assert b_name not in names(a)


def test_blocked_bookmarks_hidden(client):
    _, a = register(client)
    b_name, b = register(client)
    post_id = make_post(client, b)
    assert client.put(f"/bookmarks/POST/{post_id}", headers=a).status_code < 300
    block(client, a, b_name)
    assert client.get("/bookmarks", headers=a).json()["items"] == []


def test_blocked_learning_detail_is_404(client):
    _, a = register(client)
    b_name, b = register(client)
    learning = client.post(
        "/learnings",
        json={"title": "x", "takeaway": "y", "category": "z", "publishing_type": "PUBLIC"},
        headers=b,
    )
    assert learning.status_code == 201, learning.text
    learning_id = learning.json()["id"]
    assert client.get(f"/learnings/{learning_id}", headers=a).status_code == 200
    block(client, a, b_name)
    assert client.get(f"/learnings/{learning_id}", headers=a).status_code == 404


def test_report_post_emits_event_and_dedupes(client, db, posthog):
    from app.models.moderation import Report

    _, owner = register(client)
    _, reporter = register(client)
    post_id = make_post(client, owner)

    assert report_post(client, reporter, post_id, "HARASSMENT", "  rude  ").status_code == 204
    assert report_post(client, reporter, post_id, "SPAM").status_code == 204

    rows = db.query(Report).filter(Report.target_id == uuid.UUID(post_id)).all()
    assert len(rows) == 1
    assert rows[0].reason.value == "HARASSMENT"
    assert rows[0].details == "rude"
    assert rows[0].status.value == "OPEN"

    calls = reported_events(posthog)
    assert len(calls) == 1
    props = calls[0].kwargs["properties"]
    assert props["target_type"] == "POST"
    assert props["target_id"] == post_id
    assert props["reason"] == "HARASSMENT"
    assert props["auto_hidden"] is False


def test_report_validation(client):
    _, owner = register(client)
    _, reporter = register(client)
    post_id = make_post(client, owner)
    assert report_post(client, reporter, post_id, "NOPE").status_code == 422
    assert report_post(client, reporter, post_id, "OTHER", "x" * 501).status_code == 422
    assert report_post(client, reporter, post_id, "OTHER", "x" * 500).status_code == 204
    assert report_post(client, owner, post_id).status_code == 400
    assert report_post(client, reporter, str(uuid.uuid4())).status_code == 404
    assert client.post(f"/social/posts/{post_id}/report", json={"reason": "SPAM"}).status_code == (
        401
    )


def test_cannot_report_invisible_post(client):
    _, owner = register(client)
    _, other = register(client)
    post_id = make_post(client, owner, "PRIVATE")
    assert report_post(client, other, post_id).status_code == 404


def test_five_seasoned_reports_auto_hide_post_for_everyone(client, db, posthog):
    _, owner = register(client)
    reporters = [seasoned(client, db) for _ in range(5)]
    _, bystander = register(client)
    post_id = make_post(client, owner)

    for headers in reporters[:4]:
        report_post(client, headers, post_id)
    assert client.get(f"/social/posts/{post_id}").status_code == 200

    report_post(client, reporters[4], post_id)
    assert client.get(f"/social/posts/{post_id}").status_code == 404
    assert client.get(f"/social/posts/{post_id}", headers=bystander).status_code == 404
    assert client.get(f"/social/posts/{post_id}", headers=owner).status_code == 404
    assert post_id not in feed_ids(client, bystander)
    assert reported_events(posthog)[-1].kwargs["properties"]["auto_hidden"] is True


def test_fresh_or_idle_accounts_cannot_auto_hide(client, db):
    from datetime import UTC, datetime, timedelta

    from app.models.users import User

    _, owner = register(client)
    post_id = make_post(client, owner)
    for _ in range(6):
        report_post(client, register(client)[1], post_id)
    for _ in range(6):
        idle_name, idle = register(client)
        db.query(User).filter(User.username == idle_name).update(
            {User.created_at: datetime.now(UTC) - timedelta(days=30)}
        )
        db.commit()
        report_post(client, idle, post_id)
    for _ in range(6):
        _, active_but_new = register(client)
        make_post(client, active_but_new)
        report_post(client, active_but_new, post_id)
    assert client.get(f"/social/posts/{post_id}").status_code == 200


def test_auto_hide_threshold_is_configurable(client, db, monkeypatch):
    from app.configs.config import settings

    monkeypatch.setattr(settings, "AUTO_HIDE_REPORT_THRESHOLD", 2)
    _, owner = register(client)
    post_id = make_post(client, owner)
    report_post(client, seasoned(client, db), post_id)
    assert client.get(f"/social/posts/{post_id}").status_code == 200
    report_post(client, seasoned(client, db), post_id)
    assert client.get(f"/social/posts/{post_id}").status_code == 404


def test_blocked_user_can_still_report_public_post_and_profile(client):
    owner_name, owner = register(client)
    victim_name, victim = register(client)
    post_id = make_post(client, owner)
    assert block(client, owner, victim_name).status_code == 204
    assert client.get(f"/social/posts/{post_id}", headers=victim).status_code == 404
    assert report_post(client, victim, post_id).status_code == 204
    body = {"reason": "HARASSMENT"}
    assert (
        client.post(f"/users/{owner_name}/report", json=body, headers=victim).status_code == 204
    )


def test_blocked_former_friend_can_report_friends_post(client):
    owner_name, owner = register(client)
    friend_name, friend = register(client)
    client.put(f"/users/me/following/{friend_name}", headers=owner)
    client.put(f"/users/me/following/{owner_name}", headers=friend)
    post_id = make_post(client, owner, "FRIENDS")
    assert block(client, owner, friend_name).status_code == 204
    assert report_post(client, friend, post_id).status_code == 204
    _, stranger = register(client)
    assert report_post(client, stranger, post_id).status_code == 404
    private_id = make_post(client, owner, "PRIVATE")
    assert report_post(client, friend, private_id).status_code == 404


def test_report_user(client, db, posthog):
    from app.models.moderation import Report, ReportTargetType

    target_name, _ = register(client)
    reporter_name, reporter = register(client)
    body = {"reason": "HATE"}
    assert client.post(f"/users/{target_name}/report", json=body, headers=reporter).status_code == (
        204
    )
    assert client.post(
        f"/users/{reporter_name}/report", json=body, headers=reporter
    ).status_code == (400)
    assert client.post("/users/ghost_user_x/report", json=body, headers=reporter).status_code == (
        404
    )
    row = (
        db.query(Report)
        .filter(Report.target_type == ReportTargetType.USER)
        .order_by(Report.created_at.desc())
        .first()
    )
    assert row.reason.value == "HATE"
    assert reported_events(posthog)[0].kwargs["properties"]["target_type"] == "USER"


def test_admin_endpoints_require_admin(client, auth_headers):
    assert client.get("/admin/reports").status_code == 401
    assert client.get("/admin/reports", headers=auth_headers).status_code == 403
    response = client.post(
        f"/admin/reports/{uuid.uuid4()}/resolve", json={"action": "dismiss"}, headers=auth_headers
    )
    assert response.status_code == 403


def open_reports_for(client, admin, target_id):
    items = client.get("/admin/reports?size=100", headers=admin).json()["items"]
    return [item for item in items if item["target_id"] == target_id]


def test_admin_lists_and_removes_reported_post(client, admin):
    owner_name, owner = register(client)
    _, r1 = register(client)
    _, r2 = register(client)
    post_id = make_post(client, owner)
    report_post(client, r1, post_id, "SPAM", "ads")
    report_post(client, r2, post_id, "HATE")

    items = open_reports_for(client, admin, post_id)
    assert len(items) == 2
    assert items[0]["target_username"] == owner_name
    assert items[0]["target_preview"] == "hello world"
    assert items[0]["target_report_count"] == 2
    assert items[0]["target_hidden"] is False

    result = client.post(
        f"/admin/reports/{items[0]['id']}/resolve", json={"action": "remove"}, headers=admin
    )
    assert result.status_code == 200, result.text
    assert result.json() == {"resolved": 2, "status": "REMOVED"}
    assert client.get(f"/social/posts/{post_id}", headers=owner).status_code == 404
    assert open_reports_for(client, admin, post_id) == []
    removed = client.get("/admin/reports?status=REMOVED&size=100", headers=admin).json()["items"]
    assert {item["target_id"] for item in removed} >= {post_id}


def test_admin_dismiss_unhides_auto_hidden_post(client, db, admin):
    _, owner = register(client)
    post_id = make_post(client, owner)
    for _ in range(5):
        report_post(client, seasoned(client, db), post_id)
    assert client.get(f"/social/posts/{post_id}").status_code == 404

    report_id = open_reports_for(client, admin, post_id)[0]["id"]
    result = client.post(
        f"/admin/reports/{report_id}/resolve", json={"action": "dismiss"}, headers=admin
    )
    assert result.json() == {"resolved": 5, "status": "DISMISSED"}
    assert client.get(f"/social/posts/{post_id}").status_code == 200
    again = client.post(
        f"/admin/reports/{report_id}/resolve", json={"action": "remove"}, headers=admin
    )
    assert again.status_code == 409
    assert client.get(f"/social/posts/{post_id}").status_code == 200


def test_admin_remove_user_suspends_account(client, admin):
    target_name, target = register(client)
    _, reporter = register(client)
    client.post(f"/users/{target_name}/report", json={"reason": "HARASSMENT"}, headers=reporter)
    items = client.get("/admin/reports?size=100", headers=admin).json()["items"]
    report = next(item for item in items if item["target_username"] == target_name)
    assert report["target_type"] == "USER"

    result = client.post(
        f"/admin/reports/{report['id']}/resolve", json={"action": "remove"}, headers=admin
    )
    assert result.status_code == 200
    assert client.get("/users/me", headers=target).status_code == 403
    assert client.get(f"/users/profile/{target_name}").status_code == 404


def test_admin_resolve_validation(client, admin):
    assert (
        client.post(
            f"/admin/reports/{uuid.uuid4()}/resolve", json={"action": "dismiss"}, headers=admin
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/admin/reports/{uuid.uuid4()}/resolve", json={"action": "nuke"}, headers=admin
        ).status_code
        == 422
    )


def test_notify_skips_blocked_actor(client, db):
    from app.models.notifications import Notification, NotificationType
    from app.models.users import User
    from app.services.notifications import notify

    a_name, a = register(client)
    b_name, _ = register(client)
    block(client, a, b_name)
    a_id = db.query(User.id).filter(User.username == a_name).scalar()
    b_id = db.query(User.id).filter(User.username == b_name).scalar()
    notify(db, a_id, NotificationType.FOLLOW, actor_id=b_id)
    db.commit()
    assert db.query(Notification).filter(Notification.user_id == a_id).count() == 0
