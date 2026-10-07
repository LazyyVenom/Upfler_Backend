import datetime


def iso(days_ago=0):
    today = datetime.datetime.now(datetime.UTC).date()
    return (today - datetime.timedelta(days=days_ago)).isoformat()


def log(client, headers, habit, value, days_ago=0):
    client.post(
        "/habits/logs",
        json={"template_id": habit, "value": value, "date": iso(days_ago)},
        headers=headers,
    )


def utc_today():
    return datetime.datetime.now(datetime.UTC).date()


def test_stats_include_status_per_day(client, auth_headers, habit):
    log(client, auth_headers, habit, 5.0)
    log(client, auth_headers, habit, 1.0, days_ago=1)
    body = client.get(f"/habits/me/{habit}/stats", headers=auth_headers).json()
    assert body["days"][iso()]["status"] == "COMPLETE"
    assert body["days"][iso(1)]["status"] == "INCOMPLETE"
    assert body["target_value"] == 5.0


def test_streak_not_truncated_by_month_range(client, auth_headers, habit, db):
    from app.models.habits.habit_loggings import HabitLogging, Status
    from app.models.users import User

    user = db.query(User).order_by(User.created_at.desc()).first()
    db.add_all(
        HabitLogging(
            user_id=user.id,
            template_id=habit,
            value=5.0,
            date=utc_today() - datetime.timedelta(days=days_ago),
            status=Status.COMPLETE,
        )
        for days_ago in range(31, 40)
    )
    db.commit()
    for days_ago in range(30, -1, -1):
        log(client, auth_headers, habit, 5.0, days_ago)
    today = utc_today()
    body = client.get(
        f"/habits/me/{habit}/stats?year={today.year}&month={today.month}", headers=auth_headers
    ).json()
    assert body["streak"] == 40
    assert body["longest_streak"] == 40


def test_month_end_clipped_to_today(client, auth_headers, habit):
    today = utc_today()
    body = client.get(
        f"/habits/me/{habit}/stats?year={today.year}&month={today.month}", headers=auth_headers
    ).json()
    assert body["end_date"] == today.isoformat()


def test_overview_single_request(client, auth_headers, habit):
    log(client, auth_headers, habit, 5.0)
    body = client.get("/habits/me/stats/overview?days=10", headers=auth_headers).json()
    assert len(body["habits"]) == 1
    assert len(body["habits"][0]["days"]) == 10
    assert body["today"] == {"completed": 1, "total": 1, "rate": 1.0}
    assert body["daily_summary"][-1]["percentage"] == 100


def test_overview_days_bounds(client, auth_headers):
    assert client.get("/habits/me/stats/overview?days=0", headers=auth_headers).status_code == 422
    assert client.get("/habits/me/stats/overview?days=32", headers=auth_headers).status_code == 422


def test_overview_empty_user(client, auth_headers):
    body = client.get("/habits/me/stats/overview", headers=auth_headers).json()
    assert body["habits"] == []
    assert body["today"] == {"completed": 0, "total": 0, "rate": 0.0}


def test_month_only_end_clipped_to_today(client, auth_headers, habit):
    today = utc_today()
    body = client.get(f"/habits/me/{habit}/stats?month={today.month}", headers=auth_headers).json()
    assert body["end_date"] == today.isoformat()
