import uuid

import pytest


def register(client):
    suffix = uuid.uuid4().hex[:8]
    name = f"r{suffix}"
    response = client.post(
        "/auth/register",
        json={
            "email": f"{suffix}@example.com",
            "username": name,
            "first_name": "Rep",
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


def comment(client, headers, post_id, content="rude words"):
    response = client.post(
        f"/social/posts/{post_id}/comments", json={"content": content}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def report(client, headers, comment_id, reason="HARASSMENT", details=None):
    body = {"reason": reason}
    if details is not None:
        body["details"] = details
    return client.post(f"/social/comments/{comment_id}/report", json=body, headers=headers)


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


def listed_ids(client, post_id, headers=None):
    response = client.get(f"/social/posts/{post_id}/comments", headers=headers or {})
    assert response.status_code == 200, response.text
    return [item["id"] for item in response.json()["items"]]


@pytest.fixture()
def admin(client, db):
    from app.models.users import AccountType, User

    name, headers = register(client)
    user = db.query(User).filter(User.username == name).one()
    user.account_type = AccountType.ADMIN
    db.commit()
    return headers


def comment_reports(client, admin, comment_id, status="OPEN"):
    items = client.get(f"/admin/reports?status={status}&size=100", headers=admin).json()["items"]
    return [item for item in items if item["target_id"] == comment_id]


def test_report_comment_files_once(client, db):
    from app.models.moderation import Report, ReportTargetType

    _, owner = register(client)
    _, author = register(client)
    _, reporter = register(client)
    post_id = make_post(client, owner)
    comment_id = comment(client, author, post_id)

    assert report(client, reporter, comment_id, "HARASSMENT", "  mean ").status_code == 204
    assert report(client, reporter, comment_id, "SPAM").status_code == 204
    rows = db.query(Report).filter(Report.target_id == uuid.UUID(comment_id)).all()
    assert len(rows) == 1
    assert rows[0].target_type == ReportTargetType.COMMENT
    assert rows[0].details == "mean"
    assert report(client, owner, comment_id).status_code == 204


def test_report_rules(client):
    _, owner = register(client)
    _, author = register(client)
    _, stranger = register(client)
    post_id = make_post(client, owner)
    comment_id = comment(client, author, post_id)

    assert report(client, author, comment_id).status_code == 400
    assert report(client, stranger, str(uuid.uuid4())).status_code == 404
    assert report(client, stranger, comment_id, "NOPE").status_code == 422
    assert (
        client.post(f"/social/comments/{comment_id}/report", json={"reason": "SPAM"}).status_code
        == 401
    )


def test_cannot_report_invisible_comment(client):
    owner_name, owner = register(client)
    _, stranger = register(client)
    blocker_name, blocker = register(client)
    private_post = make_post(client, owner, "PRIVATE")
    private_comment = comment(client, owner, private_post)
    assert report(client, stranger, private_comment).status_code == 404

    public_post = make_post(client, owner)
    public_comment = comment(client, owner, public_post)
    assert client.post(f"/users/{owner_name}/block", headers=blocker).status_code == 204
    assert report(client, blocker, public_comment).status_code == 204


def test_five_seasoned_reports_auto_hide_and_admin_restores(client, db, admin):
    _, owner = register(client)
    author_name, author = register(client)
    post_id = make_post(client, owner)
    comment_id = comment(client, author, post_id, "x" * 300)

    reporters = [seasoned(client, db) for _ in range(5)]
    for headers in reporters[:4]:
        assert report(client, headers, comment_id).status_code == 204
    assert comment_id in listed_ids(client, post_id)

    report(client, reporters[4], comment_id)
    assert comment_id not in listed_ids(client, post_id)
    assert comment_id not in listed_ids(client, post_id, author)
    assert client.get(f"/social/posts/{post_id}", headers=owner).json()["comments_count"] == 0

    items = comment_reports(client, admin, comment_id)
    assert len(items) == 5
    assert items[0]["target_type"] == "COMMENT"
    assert items[0]["target_username"] == author_name
    assert items[0]["target_preview"] == "x" * 280
    assert items[0]["target_hidden"] is True
    assert items[0]["target_report_count"] == 5

    result = client.post(
        f"/admin/reports/{items[0]['id']}/resolve", json={"action": "dismiss"}, headers=admin
    )
    assert result.json() == {"resolved": 5, "status": "DISMISSED"}
    assert comment_id in listed_ids(client, post_id)


def test_admin_remove_deletes_comment_for_good(client, db, admin):
    from app.models.comments import PostComment
    from app.models.moderation import Report
    from app.models.notifications import Notification

    _, owner = register(client)
    _, author = register(client)
    mentioned_name, mentioned = register(client)
    reporters = [register(client)[1] for _ in range(2)]
    post_id = make_post(client, owner)
    comment_id = comment(client, author, post_id, f"@{mentioned_name} rude")
    for headers in reporters:
        report(client, headers, comment_id)

    first, second = (item["id"] for item in comment_reports(client, admin, comment_id))
    result = client.post(
        f"/admin/reports/{first}/resolve", json={"action": "remove"}, headers=admin
    )
    assert result.status_code == 200, result.text
    assert result.json() == {"resolved": 2, "status": "REMOVED"}

    db.expire_all()
    assert db.get(PostComment, uuid.UUID(comment_id)) is None
    assert db.query(Report).filter(Report.target_id == uuid.UUID(comment_id)).count() == 0
    assert (
        db.query(Notification)
        .filter(Notification.type.in_(["COMMENT", "MENTION"]))
        .filter(
            (Notification.entity_key == comment_id)
            | (Notification.payload["comment_id"].astext == comment_id)
        )
        .count()
        == 0
    )
    assert comment_id not in listed_ids(client, post_id, owner)
    again = client.post(
        f"/admin/reports/{second}/resolve", json={"action": "dismiss"}, headers=admin
    )
    assert again.status_code == 404


def test_resolving_twice_is_409(client, admin):
    _, owner = register(client)
    _, author = register(client)
    _, reporter = register(client)
    post_id = make_post(client, owner)
    comment_id = comment(client, author, post_id)
    report(client, reporter, comment_id)
    report_id = comment_reports(client, admin, comment_id)[0]["id"]

    first = client.post(
        f"/admin/reports/{report_id}/resolve", json={"action": "dismiss"}, headers=admin
    )
    assert first.status_code == 200
    again = client.post(
        f"/admin/reports/{report_id}/resolve", json={"action": "remove"}, headers=admin
    )
    assert again.status_code == 409
    assert comment_id in listed_ids(client, post_id)


def test_deleting_comment_deletes_its_reports(client, db):
    from app.models.moderation import Report

    _, owner = register(client)
    _, author = register(client)
    _, reporter = register(client)
    post_id = make_post(client, owner)
    comment_id = comment(client, author, post_id)
    report(client, reporter, comment_id)
    assert client.delete(f"/social/comments/{comment_id}", headers=author).status_code == 204
    assert db.query(Report).filter(Report.target_id == uuid.UUID(comment_id)).count() == 0
