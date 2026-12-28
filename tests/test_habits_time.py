import datetime
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from _clock import mark_logs_on_time, utc_today


def wednesday():
    today = utc_today()
    return today - datetime.timedelta(days=(today.weekday() - 2) % 7)


@pytest.fixture()
def fixed_today(monkeypatch):
    day = wednesday()
    monkeypatch.setattr("app.services.habits.local_today", lambda tz=None: day)
    return day


def retarget(client, headers, habit, target, target_type):
    response = client.post(
        "/habits",
        json={
            "template_id": habit,
            "target_value": target,
            "target_type": target_type,
            "publishing_type": "PUBLIC",
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text


def log(client, headers, habit, value, day, mode="SET", request_id=None):
    body = {"template_id": habit, "value": value, "date": day.isoformat(), "mode": mode}
    if request_id:
        body["client_request_id"] = request_id
    return client.post("/habits/logs", json=body, headers=headers)


def xp(client, headers):
    return client.get("/xp/me", headers=headers).json()["xp"]


def register(client):
    suffix = uuid.uuid4().hex[:8]
    token = client.post(
        "/auth/register",
        json={
            "email": f"{suffix}@example.com",
            "username": f"u{suffix}",
            "first_name": "O",
            "password": "password123",
        },
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_weekly_habit_completes_on_period_total(client, auth_headers, habit, fixed_today):
    retarget(client, auth_headers, habit, 3, "WEEKLY")
    monday = fixed_today - datetime.timedelta(days=2)
    tuesday = fixed_today - datetime.timedelta(days=1)
    first = log(client, auth_headers, habit, 1, monday)
    assert first.json()["status"] == "INCOMPLETE"
    log(client, auth_headers, habit, 1, tuesday)
    done = log(client, auth_headers, habit, 1, fixed_today)
    assert done.json()["status"] == "COMPLETE"
    assert done.json()["rewards"]["xp"] == 50
    statuses = {
        row["date"]: row["status"]
        for row in client.get(f"/habits/logs?template_id={habit}", headers=auth_headers).json()
    }
    assert set(statuses.values()) == {"COMPLETE"}
    again = log(client, auth_headers, habit, 1, fixed_today, mode="INCREMENT")
    assert again.json()["rewards"] is None
    assert xp(client, auth_headers) == 50
    client.delete(f"/habits/logs/{first.json()['id']}", headers=auth_headers)
    assert xp(client, auth_headers) == 50
    tuesday_log = log(client, auth_headers, habit, 0, tuesday)
    assert tuesday_log.json()["status"] == "INCOMPLETE"
    assert xp(client, auth_headers) == 0


def test_removing_weekly_habit_revokes_period_reward(client, auth_headers, habit, fixed_today):
    retarget(client, auth_headers, habit, 2, "WEEKLY")
    log(client, auth_headers, habit, 2, fixed_today)
    assert xp(client, auth_headers) == 50
    client.delete(f"/habits/{habit}", headers=auth_headers)
    assert xp(client, auth_headers) == 0


def test_weekly_progress_uses_calendar_week(client, auth_headers, habit, fixed_today):
    retarget(client, auth_headers, habit, 10, "WEEKLY")
    log(client, auth_headers, habit, 4, fixed_today - datetime.timedelta(days=3))
    log(client, auth_headers, habit, 2, fixed_today)
    assert client.get("/habits/me", headers=auth_headers).json()[0]["value"] == 2


def test_monthly_progress_uses_calendar_month(client, auth_headers, habit, monkeypatch):
    day = utc_today().replace(day=2)
    if day > utc_today():
        day = utc_today()
    monkeypatch.setattr("app.services.habits.local_today", lambda tz=None: day)
    retarget(client, auth_headers, habit, 10, "MONTHLY")
    log(client, auth_headers, habit, 4, day.replace(day=1) - datetime.timedelta(days=1))
    log(client, auth_headers, habit, 3, day)
    assert client.get("/habits/me", headers=auth_headers).json()[0]["value"] == 3


def test_retarget_recomputes_status_and_streak(client, auth_headers, habit):
    created = log(client, auth_headers, habit, 5, utc_today()).json()
    assert created["status"] == "COMPLETE"
    retarget(client, auth_headers, habit, 10, "DAILY")
    rows = client.get(f"/habits/logs?template_id={habit}", headers=auth_headers).json()
    assert rows[0]["status"] == "INCOMPLETE"
    assert client.get("/habits/me", headers=auth_headers).json()[0]["streak"] == 0


@pytest.mark.parametrize("raw", ["NaN", "Infinity", "-Infinity"])
def test_habit_log_rejects_non_finite_value(client, auth_headers, habit, raw):
    body = f'{{"template_id": "{habit}", "value": {raw}, "date": "{utc_today().isoformat()}"}}'
    response = client.post(
        "/habits/logs",
        content=body,
        headers={**auth_headers, "Content-Type": "application/json"},
    )
    assert response.status_code == 422


def test_increment_with_same_request_id_is_applied_once(client, auth_headers, habit):
    request_id = str(uuid.uuid4())
    log(client, auth_headers, habit, 2, utc_today(), mode="INCREMENT", request_id=request_id)
    retry = log(
        client, auth_headers, habit, 2, utc_today(), mode="INCREMENT", request_id=request_id
    )
    assert retry.status_code == 200
    assert retry.json()["value"] == 2


def test_parallel_habit_logs_do_not_deadlock(client, auth_headers, habit_fixtures):
    templates = []
    for index in range(6):
        created = client.post(
            "/habits/templates",
            json={
                "category_id": str(habit_fixtures["category"].id),
                "name": f"Parallel {index}",
                "habit_type": "POSITIVE",
                "unit_id": str(habit_fixtures["unit"].id),
            },
            headers=auth_headers,
        ).json()["id"]
        retarget(client, auth_headers, created, 1, "DAILY")
        templates.append(created)
    with ThreadPoolExecutor(max_workers=6) as pool:
        codes = list(
            pool.map(
                lambda template: log(client, auth_headers, template, 1, utc_today()).status_code,
                templates,
            )
        )
    assert codes == [200] * 6
    assert xp(client, auth_headers) == 300


def test_parallel_task_completion_respects_daily_cap(client, auth_headers):
    ids = [
        client.post("/tasks", json={"title": f"t{index}"}, headers=auth_headers).json()["id"]
        for index in range(14)
    ]
    with ThreadPoolExecutor(max_workers=7) as pool:
        codes = list(
            pool.map(
                lambda task_id: (
                    client.patch(
                        f"/tasks/{task_id}", json={"completed": True}, headers=auth_headers
                    ).status_code
                ),
                ids,
            )
        )
    assert codes == [200] * 14
    assert xp(client, auth_headers) == 300


def test_other_users_unapproved_template_is_hidden(client, auth_headers, habit):
    other = register(client)
    listed = client.get("/habits/templates", headers=other).json()["items"]
    assert habit not in [row["id"] for row in listed]
    client.post(
        "/habits",
        json={
            "template_id": habit,
            "target_value": 5,
            "target_type": "DAILY",
            "publishing_type": "PRIVATE",
        },
        headers=auth_headers,
    )
    assert client.get(f"/habits/templates/{habit}", headers=other).status_code == 404
    mine = client.get("/habits/templates", headers=auth_headers).json()["items"]
    assert habit in [row["id"] for row in mine]


def test_habit_units_are_listed(client, auth_headers, habit_fixtures):
    response = client.get("/habits/units", headers=auth_headers)
    assert response.status_code == 200
    assert str(habit_fixtures["unit"].id) in [row["id"] for row in response.json()]


def test_future_stats_period_is_422(client, auth_headers, habit):
    year = utc_today().year + 1
    response = client.get(f"/habits/me/{habit}/stats?year={year}", headers=auth_headers)
    assert response.status_code == 422


def test_owner_sees_own_private_habit_processed_stats(client, auth_headers, habit):
    client.post(
        "/habits",
        json={
            "template_id": habit,
            "target_value": 5,
            "target_type": "DAILY",
            "publishing_type": "PRIVATE",
        },
        headers=auth_headers,
    )
    username = client.get("/users/me", headers=auth_headers).json()["username"]
    url = f"/habits/users/{username}/{habit}/stats/processed"
    assert client.get(url, headers=auth_headers).status_code == 200
    assert client.get(url, headers=register(client)).status_code == 404


def focus_body(template_id, end, seconds=1500):
    return {
        "kind": "TIMER",
        "mode": "FOCUS",
        "template_id": template_id,
        "planned_seconds": seconds,
        "duration_seconds": seconds,
        "started_at": (end - datetime.timedelta(seconds=seconds)).isoformat(),
        "ended_at": end.isoformat(),
        "completed": True,
        "log_to_habit": True,
        "client_session_id": str(uuid.uuid4()),
    }


def test_focus_session_logs_to_its_local_end_date(client, auth_headers, minutes_habit):
    end = datetime.datetime.now(datetime.UTC) - datetime.timedelta(hours=30)
    created = client.post(
        "/focus/sessions", json=focus_body(minutes_habit, end), headers=auth_headers
    )
    assert created.status_code == 201
    rows = client.get(f"/habits/logs?template_id={minutes_habit}", headers=auth_headers).json()
    assert [row["date"] for row in rows] == [end.date().isoformat()]


def test_parallel_focus_delete_reverts_once(client, auth_headers, minutes_habit):
    end = datetime.datetime.now(datetime.UTC) - datetime.timedelta(minutes=1)
    log(client, auth_headers, minutes_habit, 60, end.date())
    session = client.post(
        "/focus/sessions", json=focus_body(minutes_habit, end, seconds=60), headers=auth_headers
    ).json()
    url = f"/focus/sessions/{session['id']}?revert_log=true"
    with ThreadPoolExecutor(max_workers=3) as pool:
        codes = sorted(
            pool.map(lambda _: client.delete(url, headers=auth_headers).status_code, range(3))
        )
    assert codes[0] == 204
    assert set(codes[1:]) <= {204, 404}
    rows = client.get(f"/habits/logs?template_id={minutes_habit}", headers=auth_headers).json()
    assert rows[0]["value"] == 60


def test_focus_default_template_must_be_taken(client, auth_headers, habit):
    other = register(client)
    response = client.put(
        "/focus/settings",
        json={
            "focus_minutes": 25,
            "short_break_minutes": 5,
            "long_break_minutes": 15,
            "long_break_interval": 4,
            "auto_log": True,
            "default_template_id": habit,
        },
        headers=other,
    )
    assert response.status_code == 404


def test_task_validation_and_ownership(client, auth_headers):
    assert client.post("/tasks", json={"title": ""}, headers=auth_headers).status_code == 422
    assert client.post("/tasks", json={"title": "x" * 201}, headers=auth_headers).status_code == 422
    assert (
        client.post(
            "/tasks", json={"title": "t", "completed": None}, headers=auth_headers
        ).status_code
        == 422
    )
    task = client.post(
        "/tasks",
        json={"title": "t", "end_time": "2030-01-01T00:00:00Z"},
        headers=auth_headers,
    ).json()
    cleared = client.patch(f"/tasks/{task['id']}", json={"end_time": None}, headers=auth_headers)
    assert cleared.json()["end_time"] is None
    other = register(client)
    assert (
        client.patch(f"/tasks/{task['id']}", json={"title": "x"}, headers=other).status_code == 404
    )
    assert client.delete(f"/tasks/{task['id']}", headers=other).status_code == 404


def test_goal_validation(client, auth_headers):
    bad = client.post(
        "/goals", json={"title": "", "publishing_type": "PUBLIC"}, headers=auth_headers
    )
    assert bad.status_code == 422
    good = client.post(
        "/goals",
        json={"title": "Ship", "quote": "q", "publishing_type": "PUBLIC"},
        headers=auth_headers,
    )
    assert good.status_code == 201
    assert good.json()["title"] == "Ship"


def test_weekly_stats_and_overview_follow_period(client, auth_headers, habit, monkeypatch, db):
    day = wednesday()
    monkeypatch.setattr("app.services.habits.local_today", lambda tz=None: day)
    monkeypatch.setattr("app.services.habit_stats.local_today", lambda tz=None: day)
    retarget(client, auth_headers, habit, 2, "WEEKLY")
    log(client, auth_headers, habit, 1, day - datetime.timedelta(days=1))
    log(client, auth_headers, habit, 1, day - datetime.timedelta(days=2))
    mark_logs_on_time(db, habit, day)
    stats = client.get(f"/habits/me/{habit}/stats", headers=auth_headers).json()
    assert stats["total_count"] == 1
    assert stats["streak"] == 1
    overview = client.get("/habits/me/stats/overview", headers=auth_headers).json()
    assert overview["today"]["completed"] == 1


def test_parallel_avatar_saves_upsert_and_count_versions(client, auth_headers):
    payload = {
        "loadout": {"hairStyle": "trainer", "skinTone": "peach"},
        "svg_data": "data:image/svg+xml;utf8,<svg viewBox='0 0 32 32'></svg>",
    }
    with ThreadPoolExecutor(max_workers=4) as pool:
        codes = list(
            pool.map(
                lambda _: client.put("/avatars/me", json=payload, headers=auth_headers).status_code,
                range(8),
            )
        )
    assert codes == [200] * 8
    assert client.get("/avatars/me", headers=auth_headers).json()["version"] == 8


def test_switching_target_type_does_not_re_award_same_logs(
    client, auth_headers, habit, fixed_today
):
    log(client, auth_headers, habit, 5, fixed_today)
    assert xp(client, auth_headers) == 50
    for target_type in ("WEEKLY", "MONTHLY", "DAILY", "WEEKLY"):
        retarget(client, auth_headers, habit, 5, target_type)
        assert xp(client, auth_headers) == 50
        log(client, auth_headers, habit, 1, fixed_today, mode="INCREMENT")
        assert xp(client, auth_headers) == 50
    events = client.get("/rewards/me", headers=auth_headers).json()
    assert [e["source_type"] for e in events].count("HABIT_COMPLETE") == 1


def test_retarget_revokes_and_restores_window_reward(client, auth_headers, habit, fixed_today):
    log(client, auth_headers, habit, 5, fixed_today)
    assert xp(client, auth_headers) == 50
    retarget(client, auth_headers, habit, 10, "DAILY")
    assert xp(client, auth_headers) == 0
    retarget(client, auth_headers, habit, 5, "DAILY")
    assert xp(client, auth_headers) == 50


def test_private_habit_stats_look_missing_to_others(client, auth_headers, habit):
    client.post(
        "/habits",
        json={"template_id": habit, "target_value": 5, "publishing_type": "PRIVATE"},
        headers=auth_headers,
    )
    username = client.get("/users/me", headers=auth_headers).json()["username"]
    hidden = client.get(f"/habits/users/{username}/{habit}/stats/processed")
    missing = client.get(f"/habits/users/{username}/{uuid.uuid4()}/stats/processed")
    assert hidden.status_code == missing.status_code == 404
    assert hidden.json() == missing.json()
