import random
import uuid
from datetime import datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from app.db.seed import run as seed_base
from app.models.focus import FocusSession
from app.models.follows import Follow
from app.models.habits.user_habits import UserHabit
from app.models.notifications import Notification
from app.models.users import User
from app.schemas.leaderboards import (
    LeaderboardCategory,
    LeaderboardPeriod,
    LeaderboardScope,
)
from app.services.focus import focus_stats
from app.services.leaderboards import get_leaderboard
from seed_data.seed_demo import DEMO_USERNAME, TEMPLATES, _focus_schedule, run_demo


def test_run_demo_is_idempotent_and_consistent(db):
    seed_base()
    run_demo(db)
    first_counts = {
        "users": db.query(User).count(),
        "habits": db.query(UserHabit).count(),
        "focus": db.query(FocusSession).count(),
        "follows": db.query(Follow).count(),
        "notifications": db.query(Notification).count(),
    }
    run_demo(db)
    db.expire_all()

    assert first_counts == {
        "users": db.query(User).count(),
        "habits": db.query(UserHabit).count(),
        "focus": db.query(FocusSession).count(),
        "follows": db.query(Follow).count(),
        "notifications": db.query(Notification).count(),
    }

    demo = db.query(User).filter(User.username == DEMO_USERNAME).one()
    assert demo.xp_points > 0
    assert demo.timezone == "Asia/Kolkata"

    habits = db.query(UserHabit).filter(UserHabit.user_id == demo.id).all()
    assert 5 <= len(habits) <= 7
    assert any(habit.current_streak_count > 0 for habit in habits)
    assert any(habit.longest_streak_count > habit.current_streak_count for habit in habits)

    assert db.query(Follow).filter(Follow.following_id == demo.id).count() > 0
    assert db.query(Notification).filter(Notification.user_id == demo.id).count() > 0

    board = get_leaderboard(
        db,
        demo,
        LeaderboardCategory.XP,
        LeaderboardPeriod.ALL,
        LeaderboardScope.GLOBAL,
        1,
        50,
    )
    assert any(item["username"] == DEMO_USERNAME for item in board["items"])
    assert board["me"]["rank"] >= 1

    assert focus_stats(db, demo, None, None)["total_seconds"] > 0


def test_fresh_user_sees_seeded_templates(db, client, auth_headers):
    seed_base()
    run_demo(db)
    for name, _, _ in TEMPLATES:
        response = client.get(
            "/habits/templates", params={"search_query": name}, headers=auth_headers
        )
        assert response.status_code == 200
        assert name in [row["name"] for row in response.json()["items"]]


def test_focus_schedule_never_overlaps_at_any_time_of_day():
    zone = ZoneInfo("Asia/Kolkata")
    templates = {
        name: SimpleNamespace(id=uuid.uuid4())
        for name in ("Deep Code Practice", "Morning Meditation", "Deep Work Focus Blocks")
    }
    midnight = datetime(2026, 10, 14, tzinfo=zone)
    for step in range(24 * 6):
        now = midnight + timedelta(minutes=10 * step)
        schedule = _focus_schedule("demo", templates, zone, now.date(), now, random.Random(42))
        spans = []
        for _, session, brk in schedule:
            spans.append((session["started_at"], session["ended_at"]))
            if brk is not None:
                spans.append((brk["started_at"], brk["ended_at"]))
        spans.sort()
        for (_, previous_end), (next_start, _) in zip(spans, spans[1:], strict=False):
            assert previous_end <= next_start, now


def test_seeds_refuse_to_run_in_production(db, monkeypatch):
    from app.configs.config import settings
    from seed_data import seed_demo, seed_social

    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    before = db.query(User).count()
    with pytest.raises(SystemExit, match="production"):
        seed_demo.main()
    with pytest.raises(SystemExit, match="production"):
        run_demo(db)
    with pytest.raises(SystemExit, match="production"):
        seed_social.seed_social_data()
    assert db.query(User).count() == before


def test_demo_password_goes_to_stdout_not_logs(monkeypatch, capsys, caplog):
    from seed_data import seed_demo

    monkeypatch.setattr(seed_demo, "run_demo", lambda db: {"created": True})
    monkeypatch.setattr(seed_demo, "DEMO_PASSWORD", "pw-visible-once")
    with caplog.at_level("INFO"):
        seed_demo.main()
    assert "pw-visible-once" in capsys.readouterr().out
    assert "pw-visible-once" not in caplog.text
