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
