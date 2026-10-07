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
