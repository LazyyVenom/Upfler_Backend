import datetime


def utc_today():
    return datetime.datetime.now(datetime.UTC).date()


def days_ago(days):
    return (utc_today() - datetime.timedelta(days=days)).isoformat()


def xp(client, headers):
    return client.get("/xp/me", headers=headers).json()["xp"]


def treats(client, headers):
    return client.get("/wallet/me", headers=headers).json()["treats"]


def log(client, headers, template_id, date, value=5.0):
    return client.post(
        "/habits/logs",
        json={"template_id": template_id, "date": date, "value": value},
        headers=headers,
    )


def test_removing_habit_revokes_rewards_so_retake_cannot_farm(client, auth_headers, habit):
    assert log(client, auth_headers, habit, days_ago(0)).json()["rewards"]["xp"] == 50
    assert client.delete(f"/habits/{habit}", headers=auth_headers).status_code == 204
    assert xp(client, auth_headers) == 0
    assert treats(client, auth_headers) == 0
    retake = client.post(
        "/habits",
        json={"template_id": habit, "target_value": 5.0, "target_type": "DAILY"},
        headers=auth_headers,
    )
    assert retake.status_code == 201
    log(client, auth_headers, habit, days_ago(0))
    assert xp(client, auth_headers) == 50


def test_future_habit_log_is_rejected(client, auth_headers, habit):
    tomorrow = (utc_today() + datetime.timedelta(days=1)).isoformat()
    assert log(client, auth_headers, habit, tomorrow).status_code == 422


def test_habit_log_older_than_thirty_days_is_rejected(client, auth_headers, habit):
    assert log(client, auth_headers, habit, days_ago(31)).status_code == 422
    assert log(client, auth_headers, habit, days_ago(30)).status_code == 200


def test_backfilled_habit_log_records_but_grants_no_reward(client, auth_headers, habit):
    response = log(client, auth_headers, habit, days_ago(10))
    assert response.status_code == 200
    assert response.json()["status"] == "COMPLETE"
    assert response.json()["rewards"] is None
    assert xp(client, auth_headers) == 0
    assert treats(client, auth_headers) == 0


def test_yesterday_habit_log_is_rewarded(client, auth_headers, habit):
    assert log(client, auth_headers, habit, days_ago(1)).json()["rewards"]["xp"] == 50
    assert xp(client, auth_headers) == 50


def make_task(client, headers, title="t"):
    return client.post("/tasks", json={"title": title}, headers=headers).json()["id"]


def complete_task(client, headers, task_id):
    return client.patch(f"/tasks/{task_id}", json={"completed": True}, headers=headers)


def test_capped_award_grants_no_treats_or_pet_xp(client, auth_headers):
    for index in range(10):
        complete_task(client, auth_headers, make_task(client, auth_headers, f"t{index}"))
    assert xp(client, auth_headers) == 300
    assert treats(client, auth_headers) == 10
    rewards = complete_task(client, auth_headers, make_task(client, auth_headers)).json()["rewards"]
    assert (rewards["xp"], rewards["treats"], rewards["pet_xp"]) == (0, 0, 0)
    assert treats(client, auth_headers) == 10


def test_habit_complete_daily_cap(client, auth_headers, db):
    import uuid

    from app.models.rewards import RewardSource
    from app.models.users import User
    from app.services.rewards import award

    user = db.query(User).order_by(User.created_at.desc()).first()
    for _ in range(11):
        award(db, user, RewardSource.HABIT_COMPLETE, str(uuid.uuid4()))
    db.commit()
    assert xp(client, auth_headers) == 500
    assert treats(client, auth_headers) == 20


def focus_body(end, seconds=1500, duration=None):
    import uuid

    return {
        "kind": "TIMER",
        "mode": "FOCUS",
        "duration_seconds": duration or seconds,
        "started_at": (end - datetime.timedelta(seconds=seconds)).isoformat(),
        "ended_at": end.isoformat(),
        "completed": True,
        "client_session_id": str(uuid.uuid4()),
    }


def now():
    return datetime.datetime.now(datetime.UTC)


def test_overlapping_focus_session_is_409(client, auth_headers):
    end = now()
    assert client.post("/focus/sessions", json=focus_body(end), headers=auth_headers).status_code == 201
    overlap = focus_body(end - datetime.timedelta(seconds=600))
    assert client.post("/focus/sessions", json=overlap, headers=auth_headers).status_code == 409
    adjacent = focus_body(end - datetime.timedelta(seconds=1500))
    assert client.post("/focus/sessions", json=adjacent, headers=auth_headers).status_code == 201
    assert xp(client, auth_headers) == 40


def test_focus_session_ending_in_future_is_422(client, auth_headers):
    body = focus_body(now() + datetime.timedelta(minutes=5))
    assert client.post("/focus/sessions", json=body, headers=auth_headers).status_code == 422


def test_focus_session_ending_too_long_ago_is_422(client, auth_headers):
    body = focus_body(now() - datetime.timedelta(hours=49))
    assert client.post("/focus/sessions", json=body, headers=auth_headers).status_code == 422


def test_focus_session_with_inflated_duration_is_422(client, auth_headers):
    body = focus_body(now(), seconds=600, duration=3600)
    assert client.post("/focus/sessions", json=body, headers=auth_headers).status_code == 422
