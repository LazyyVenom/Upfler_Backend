import datetime

from _clock import mark_logs_on_time, on_time, utc_today


def today():
    return utc_today().isoformat()


def test_template_creation_returns_id(client, auth_headers, habit):
    response = client.get(f"/habits/templates/{habit}", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["id"] == habit


def test_progress_query_returns_rows(client, auth_headers, habit):
    response = client.get("/habits/me", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list)
    assert len(body) == 1
    assert body[0]["template_id"] == habit
    assert body[0]["target_value"] == 5.0


def test_fractional_value_does_not_break_progress(client, auth_headers, habit):
    logged = client.post(
        "/habits/logs",
        json={"template_id": habit, "value": 2.5, "date": today(), "log_note": "jog"},
        headers=auth_headers,
    )
    assert logged.status_code == 200
    assert logged.json()["value"] == 2.5

    progress = client.get("/habits/me", headers=auth_headers)
    assert progress.status_code == 200
    assert progress.json()[0]["value"] == 2.5


def test_status_reflects_target(client, auth_headers, habit):
    under = client.post(
        "/habits/logs",
        json={"template_id": habit, "value": 2.5, "date": today()},
        headers=auth_headers,
    )
    assert under.json()["status"] == "INCOMPLETE"

    over = client.post(
        "/habits/logs",
        json={"template_id": habit, "value": 6.0, "date": today()},
        headers=auth_headers,
    )
    assert over.json()["status"] == "COMPLETE"


def test_relogging_same_day_upserts(client, auth_headers, habit, db):
    from app.models.habits.habit_loggings import HabitLogging

    for value in (1.0, 2.0, 3.0):
        client.post(
            "/habits/logs",
            json={"template_id": habit, "value": value, "date": today()},
            headers=auth_headers,
        )

    count = (
        db.query(HabitLogging)
        .filter(HabitLogging.template_id == habit)
        .filter(HabitLogging.date == utc_today())
        .count()
    )
    assert count == 1


def test_streak_counts_when_today_not_logged(client, auth_headers, habit, db):
    from app.models.habits.habit_loggings import HabitLogging, Status
    from app.models.habits.user_habits import UserHabit

    user_habit = db.query(UserHabit).filter(UserHabit.template_id == habit).one()
    db.query(HabitLogging).filter(HabitLogging.template_id == habit).delete()
    db.commit()

    for offset in range(1, 11):
        db.add(
            HabitLogging(
                template_id=habit,
                user_id=user_habit.user_id,
                value=5.0,
                date=utc_today() - datetime.timedelta(days=offset),
                status=Status.COMPLETE,
                created_at=on_time(utc_today() - datetime.timedelta(days=offset)),
            )
        )
    db.commit()
    from app.services.streaks import recompute_streak

    recompute_streak(db, user_habit, utc_today())
    db.commit()

    response = client.get(f"/habits/me/{habit}/stats", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["streak"] == 10


def test_logging_unknown_template_is_404(client, auth_headers):
    response = client.post(
        "/habits/logs",
        json={
            "template_id": "00000000-0000-0000-0000-000000000000",
            "value": 1.0,
            "date": today(),
        },
        headers=auth_headers,
    )
    assert response.status_code == 404


def test_taking_unknown_template_is_404(client, auth_headers):
    response = client.post(
        "/habits",
        json={
            "template_id": "00000000-0000-0000-0000-000000000000",
            "target_value": 5.0,
            "target_type": "DAILY",
            "publishing_type": "PUBLIC",
        },
        headers=auth_headers,
    )
    assert response.status_code == 404


def test_stats_keep_fractional_values(client, auth_headers, habit):
    client.post(
        "/habits/logs",
        json={"template_id": habit, "value": 0.4, "date": today()},
        headers=auth_headers,
    )
    response = client.get(f"/habits/me/{habit}/stats", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["data"][today()] == 0.4


def test_backfilled_month_does_not_create_a_streak(client, auth_headers, habit):
    for offset in range(30, -1, -1):
        day = utc_today() - datetime.timedelta(days=offset)
        response = client.post(
            "/habits/logs",
            json={"template_id": habit, "value": 5.0, "date": day.isoformat()},
            headers=auth_headers,
        )
        assert response.status_code == 200, response.text

    stats = client.get(f"/habits/me/{habit}/stats", headers=auth_headers).json()
    assert stats["streak"] == 3
    assert stats["longest_streak"] == 3
    logs = client.get(f"/habits/logs?template_id={habit}", headers=auth_headers).json()
    assert len(logs) == 31

    me = client.get("/users/me", headers=auth_headers).json()["username"]
    board = client.get(
        "/leaderboards?category=STREAKS&period=ALL&size=100", headers=auth_headers
    ).json()
    assert next(row for row in board["items"] if row["username"] == me)["score"] == 3


def test_logs_made_on_time_keep_the_full_streak(client, auth_headers, habit, db):
    for offset in range(9, -1, -1):
        day = utc_today() - datetime.timedelta(days=offset)
        client.post(
            "/habits/logs",
            json={"template_id": habit, "value": 5.0, "date": day.isoformat()},
            headers=auth_headers,
        )
    mark_logs_on_time(db, habit)
    stats = client.get(f"/habits/me/{habit}/stats", headers=auth_headers).json()
    assert stats["streak"] == 10


def test_log_created_three_days_late_breaks_the_streak(client, auth_headers, habit, db):
    from app.models.habits.habit_loggings import HabitLogging
    from app.models.habits.user_habits import UserHabit
    from app.services.streaks import recompute_streak

    for offset in range(4, -1, -1):
        day = utc_today() - datetime.timedelta(days=offset)
        client.post(
            "/habits/logs",
            json={"template_id": habit, "value": 5.0, "date": day.isoformat()},
            headers=auth_headers,
        )
    mark_logs_on_time(db, habit)
    late = utc_today() - datetime.timedelta(days=2)
    db.query(HabitLogging).filter(
        HabitLogging.template_id == habit, HabitLogging.date == late
    ).update({HabitLogging.created_at: on_time(late + datetime.timedelta(days=3))})
    db.commit()
    user_habit = db.query(UserHabit).filter(UserHabit.template_id == habit).one()
    recompute_streak(db, user_habit, utc_today())
    db.commit()
    stats = client.get(f"/habits/me/{habit}/stats", headers=auth_headers).json()
    assert stats["streak"] == 2
