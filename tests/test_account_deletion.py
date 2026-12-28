import datetime
import uuid

import pytest
import sqlalchemy as sa
from _clock import utc_today


def register(client):
    suffix = uuid.uuid4().hex[:8]
    response = client.post(
        "/auth/register",
        json={
            "email": f"{suffix}@example.com",
            "username": f"d{suffix}",
            "first_name": "Del",
            "password": "password123",
        },
    )
    assert response.status_code == 201, response.text
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    return f"d{suffix}", headers, response.json()["refresh_token"]


def user_fk_columns():
    from app.db.database import Base

    columns = []
    for table in Base.metadata.sorted_tables:
        for column in table.columns:
            for fk in column.foreign_keys:
                if fk.column.table.name == "users":
                    columns.append(column)
    return columns


def references(db, user_id):
    counts = {}
    for column in user_fk_columns():
        query = sa.select(sa.func.count()).select_from(column.table).where(column == user_id)
        counts[f"{column.table.name}.{column.name}"] = db.execute(query).scalar()
    return counts


def make_template(client, headers, fixtures, name):
    response = client.post(
        "/habits/templates",
        json={
            "category_id": str(fixtures["category"].id),
            "name": name,
            "icon_id": str(fixtures["icon"].id),
            "habit_type": "POSITIVE",
            "unit_id": str(fixtures["unit"].id),
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def take(client, headers, template_id):
    response = client.post(
        "/habits",
        json={
            "template_id": template_id,
            "target_value": 5.0,
            "target_type": "DAILY",
            "publishing_type": "PUBLIC",
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text


def make_post(client, headers):
    response = client.post(
        "/social/posts",
        json={"content": "hello world", "publishing_type": "PUBLIC"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return uuid.UUID(response.json()["id"])


@pytest.fixture()
def populated(client, db, habit_fixtures):
    from app.models.auth_tokens import GoogleAuthCode
    from app.models.avatars import UserAvatar
    from app.models.bookmarks import Bookmark, BookmarkTarget
    from app.models.comments import PostComment
    from app.models.focus import FocusSession, UserFocusSettings
    from app.models.follows import Follow
    from app.models.goals import Goal
    from app.models.habits.habit_log_requests import HabitLogRequest
    from app.models.habits.habit_loggings import HabitLogging
    from app.models.habits.habit_templates import HabitTemplate
    from app.models.learnings import Learning
    from app.models.moderation import Block, Report, ReportReason, ReportTargetType
    from app.models.near import NearProfile
    from app.models.notifications import Notification, NotificationPreferences
    from app.models.pets import PetDailyVisit, PetSpecies, UserPet
    from app.models.posts import AttachmentType, PostAttachment, PostReaction, ReactionType
    from app.models.quotes import Quote, UserDailyQuote
    from app.models.rewards import RewardEvent, UserWallet
    from app.models.social_profiles import SocialProfile
    from app.models.tasks import Task
    from app.models.trackers import ProgressTracker, ProgressTrackerEntry, TrackerUnit
    from app.models.user_interests import UserInterest
    from app.models.users import User

    name, headers, refresh = register(client)
    other_name, other_headers, _ = register(client)
    user = db.query(User).filter(User.username == name).one()
    other = db.query(User).filter(User.username == other_name).one()
    user.google_sub = f"google-{uuid.uuid4().hex}"
    user.apple_sub = f"apple-{uuid.uuid4().hex}"
    db.commit()

    shared_template = make_template(client, headers, habit_fixtures, "Shared run")
    private_template = make_template(client, headers, habit_fixtures, "Private run")
    db.get(HabitTemplate, uuid.UUID(shared_template)).is_approved = True
    db.commit()
    take(client, headers, shared_template)
    take(client, headers, private_template)
    take(client, other_headers, shared_template)
    for headers_ in (headers, other_headers):
        logged = client.post(
            "/habits/logs",
            json={"template_id": shared_template, "value": 3.0, "date": utc_today().isoformat()},
            headers=headers_,
        )
        assert logged.status_code in (200, 201), logged.text

    post_id = make_post(client, headers)
    other_post_id = make_post(client, other_headers)
    log = db.query(HabitLogging).filter(HabitLogging.user_id == user.id).first()
    goal = Goal(user_id=user.id, title="Goal")
    task = Task(user_id=user.id, title="Task")
    learning = Learning(user_id=user.id, title="L", takeaway="T")
    species = db.get(PetSpecies, "deletion-test") or PetSpecies(
        id="deletion-test", name="Pup", adopt_cost=0
    )
    quote = Quote(text=f"Keep going {uuid.uuid4().hex}", category="GENERAL")
    tracker = ProgressTracker(user_id=user.id, title="Read", target_value=10)
    db.add_all([goal, task, learning, species, quote, tracker])
    db.flush()
    pet = UserPet(user_id=user.id, species_id=species.id, nickname="Pup")
    db.add(pet)
    db.flush()
    own_comment = PostComment(post_id=other_post_id, user_id=user.id, content="mine")
    comment_on_own_post = PostComment(post_id=post_id, user_id=other.id, content="theirs")
    db.add_all([own_comment, comment_on_own_post])
    db.flush()
    now = datetime.datetime.now(datetime.UTC)
    db.add_all(
        [
            PostAttachment(post_id=post_id, attachment_type=AttachmentType.GOAL, goal_id=goal.id),
            PostReaction(post_id=post_id, user_id=other.id, reaction_type=ReactionType.FIRE),
            PostReaction(post_id=other_post_id, user_id=user.id, reaction_type=ReactionType.FIRE),
            Follow(follower_id=user.id, following_id=other.id),
            Follow(follower_id=other.id, following_id=user.id),
            Block(blocker_id=user.id, blocked_id=other.id),
            Block(blocker_id=other.id, blocked_id=user.id),
            Report(
                reporter_id=user.id,
                target_type=ReportTargetType.POST,
                target_id=other_post_id,
                reason=ReportReason.SPAM,
                resolved_by=user.id,
            ),
            Report(
                reporter_id=other.id,
                target_type=ReportTargetType.POST,
                target_id=post_id,
                reason=ReportReason.SPAM,
            ),
            Report(
                reporter_id=other.id,
                target_type=ReportTargetType.COMMENT,
                target_id=own_comment.id,
                reason=ReportReason.SPAM,
            ),
            Report(
                reporter_id=other.id,
                target_type=ReportTargetType.COMMENT,
                target_id=comment_on_own_post.id,
                reason=ReportReason.SPAM,
            ),
            Report(
                reporter_id=other.id,
                target_type=ReportTargetType.USER,
                target_id=user.id,
                reason=ReportReason.HARASSMENT,
            ),
            Bookmark(
                user_id=user.id, target_type=BookmarkTarget.POST.value, target_id=other_post_id
            ),
            Bookmark(user_id=other.id, target_type=BookmarkTarget.POST.value, target_id=post_id),
            Bookmark(
                user_id=other.id,
                target_type=BookmarkTarget.HABIT_TEMPLATE.value,
                target_id=uuid.UUID(shared_template),
            ),
            Notification(user_id=user.id, actor_id=other.id, type="FOLLOW", category="SOCIAL"),
            Notification(user_id=other.id, actor_id=user.id, type="FOLLOW", category="SOCIAL"),
            NotificationPreferences(user_id=user.id),
            SocialProfile(user_id=user.id, platform="GITHUB", url="https://github.com/x"),
            UserAvatar(user_id=user.id, loadout={}, svg_data="<svg/>"),
            UserInterest(user_id=user.id, category_id=habit_fixtures["category"].id),
            HabitLogRequest(user_id=user.id, client_request_id=uuid.uuid4(), log_id=log.id),
            FocusSession(
                user_id=user.id,
                template_id=uuid.UUID(shared_template),
                kind="POMODORO",
                mode="FOCUS",
                duration_seconds=60,
                started_at=now,
                ended_at=now,
                habit_log_id=log.id,
                client_session_id=uuid.uuid4(),
            ),
            UserFocusSettings(user_id=user.id, default_template_id=uuid.UUID(private_template)),
            UserFocusSettings(user_id=other.id, default_template_id=uuid.UUID(shared_template)),
            NearProfile(user_id=user.id, enabled=True),
            PetDailyVisit(user_id=user.id, visit_date=now.date()),
            RewardEvent(user_id=user.id, source_type="TASK_COMPLETE", source_id="x", pet_id=pet.id),
            UserDailyQuote(user_id=user.id, quote_date=now.date(), quote_id=quote.id),
            TrackerUnit(user_id=user.id, label="pages", value="pg"),
            ProgressTrackerEntry(tracker_id=tracker.id, amount=1),
            GoogleAuthCode(
                code_hash=uuid.uuid4().hex,
                code_challenge="c" * 43,
                platform="ios",
                google_sub=user.google_sub,
                email="x@example.com",
                expires_at=now,
            ),
        ]
    )
    if db.get(UserWallet, user.id) is None:
        db.add(UserWallet(user_id=user.id, treats=5))
    db.commit()
    yield {
        "user_id": user.id,
        "username": name,
        "headers": headers,
        "refresh": refresh,
        "other_id": other.id,
        "other_headers": other_headers,
        "other_post_id": other_post_id,
        "post_id": post_id,
        "comment_ids": [own_comment.id, comment_on_own_post.id],
        "google_sub": user.google_sub,
        "shared_template": uuid.UUID(shared_template),
        "private_template": uuid.UUID(private_template),
    }
    db.rollback()
    db.query(UserPet).filter(UserPet.species_id == species.id).delete()
    db.query(Quote).filter(Quote.id == quote.id).delete()
    db.query(PetSpecies).filter(PetSpecies.id == species.id).delete()
    db.commit()


def test_every_user_table_is_populated_before_deletion(db, populated):
    empty = [name for name, count in references(db, populated["user_id"]).items() if not count]
    assert empty == []


def test_delete_account_removes_all_user_data(client, db, populated):
    from app.models.auth_tokens import GoogleAuthCode
    from app.models.bookmarks import Bookmark
    from app.models.focus import UserFocusSettings
    from app.models.habits.habit_templates import HabitTemplate
    from app.models.moderation import Report
    from app.models.posts import Post
    from app.models.users import User

    user_id = populated["user_id"]
    response = client.request(
        "DELETE",
        "/users/me",
        json={"current_password": "password123"},
        headers=populated["headers"],
    )
    assert response.status_code == 204, response.text
    db.expire_all()

    assert db.get(User, user_id) is None
    assert {k: v for k, v in references(db, user_id).items() if v} == {}
    assert db.query(Post).filter(Post.id == populated["post_id"]).count() == 0
    assert (
        db.query(Report).filter(Report.target_id.in_([user_id, populated["post_id"]])).count() == 0
    )
    assert db.query(Report).filter(Report.target_id.in_(populated["comment_ids"])).count() == 0
    assert db.query(Bookmark).filter(Bookmark.target_id == populated["post_id"]).count() == 0
    assert (
        db.query(GoogleAuthCode)
        .filter(GoogleAuthCode.google_sub == populated["google_sub"])
        .count()
        == 0
    )
    assert db.get(HabitTemplate, populated["private_template"]) is None
    shared = db.get(HabitTemplate, populated["shared_template"])
    assert shared is not None and shared.creator_id is None
    assert db.get(UserFocusSettings, populated["other_id"]).default_template_id == shared.id

    other_headers = populated["other_headers"]
    habits = client.get("/habits/me", headers=other_headers)
    assert habits.status_code == 200, habits.text
    assert str(shared.id) in habits.text
    template = client.get(f"/habits/templates/{shared.id}", headers=other_headers)
    assert template.status_code == 200, template.text
    logged = client.post(
        "/habits/logs",
        json={"template_id": str(shared.id), "value": 4.0, "date": utc_today().isoformat()},
        headers=other_headers,
    )
    assert logged.status_code in (200, 201), logged.text
    assert db.get(Post, populated["other_post_id"]) is not None
    assert db.query(Bookmark).filter(Bookmark.user_id == populated["other_id"]).count() == 1

    assert client.get("/users/me", headers=populated["headers"]).status_code in (401, 403)
    refreshed = client.post("/auth/refresh-token", json={"refresh_token": populated["refresh"]})
    assert refreshed.status_code == 401
    available = client.get(f"/users/username-available?username={populated['username']}")
    assert available.json()["available"] is True


def test_deleted_username_and_email_can_register_again(client, db):
    name, headers, _ = register(client)
    email = client.get("/users/me", headers=headers).json()["email"]
    client.request("DELETE", "/users/me", json={"current_password": "password123"}, headers=headers)
    again = client.post(
        "/auth/register",
        json={"email": email, "username": name, "first_name": "New", "password": "password123"},
    )
    assert again.status_code == 201, again.text


def test_delete_requests_posthog_person_deletion(client, db, monkeypatch):
    import app.services.account as account
    from app.models.users import User

    calls = []
    monkeypatch.setattr(account, "delete_person", calls.append)
    name, headers, _ = register(client)
    user_id = str(db.query(User.id).filter(User.username == name).scalar())
    response = client.request(
        "DELETE", "/users/me", json={"current_password": "password123"}, headers=headers
    )
    assert response.status_code == 204
    assert calls == [user_id]


def test_posthog_person_deletion_skipped_when_unconfigured(monkeypatch):
    from app.configs.config import settings
    from app.core.observability import person_deletion

    monkeypatch.setattr(settings, "POSTHOG_PROJECT_ID", "")
    assert person_deletion.delete_person("abc") is False


def test_posthog_person_deletion_calls_api(monkeypatch):
    import httpx
    from pydantic import SecretStr

    from app.configs.config import settings
    from app.core.observability import person_deletion

    seen = []

    def handler(request):
        seen.append((request.method, request.url.path, dict(request.url.params)))
        if request.method == "GET":
            return httpx.Response(200, json={"results": [{"id": "p1", "uuid": "u-1"}]})
        return httpx.Response(204)

    monkeypatch.setattr(settings, "POSTHOG_PERSONAL_API_KEY", SecretStr("phx_test"))
    monkeypatch.setattr(settings, "POSTHOG_PROJECT_ID", "42")
    monkeypatch.setattr(settings, "POSTHOG_HOST", "https://us.i.posthog.com")
    real_client = person_deletion._client

    def fake_client():
        client = real_client()
        client._transport = httpx.MockTransport(handler)
        return client

    monkeypatch.setattr(person_deletion, "_client", fake_client)
    assert person_deletion.delete_person("abc") is True
    assert seen == [
        ("GET", "/api/projects/42/persons/", {"distinct_id": "abc"}),
        ("DELETE", "/api/projects/42/persons/u-1/", {"delete_events": "true"}),
    ]


def test_posthog_person_deletion_failure_does_not_raise(monkeypatch):
    import httpx
    from pydantic import SecretStr

    from app.configs.config import settings
    from app.core.observability import person_deletion

    monkeypatch.setattr(settings, "POSTHOG_PERSONAL_API_KEY", SecretStr("phx_test"))
    monkeypatch.setattr(settings, "POSTHOG_PROJECT_ID", "42")
    monkeypatch.setattr(
        person_deletion,
        "_client",
        lambda: httpx.Client(
            base_url="https://x", transport=httpx.MockTransport(lambda r: httpx.Response(500))
        ),
    )
    assert person_deletion.delete_person("abc") is False
