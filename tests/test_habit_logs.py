import datetime


def today():
    return datetime.datetime.now(datetime.UTC).date().isoformat()


def log(client, headers, habit, value, mode="SET", day=None):
    return client.post(
        "/habits/logs",
        json={"template_id": habit, "value": value, "date": day or today(), "mode": mode},
        headers=headers,
    )


def test_increment_adds_to_existing_value(client, auth_headers, habit):
    log(client, auth_headers, habit, 2.0)
    response = log(client, auth_headers, habit, 1.5, mode="INCREMENT")
    assert response.status_code == 200
    assert response.json()["value"] == 3.5


def test_increment_flips_status_to_complete(client, auth_headers, habit):
    log(client, auth_headers, habit, 3.0)
    response = log(client, auth_headers, habit, 2.0, mode="INCREMENT")
    assert response.json()["status"] == "COMPLETE"


def test_set_mode_still_replaces(client, auth_headers, habit):
    log(client, auth_headers, habit, 4.0)
    assert log(client, auth_headers, habit, 1.0).json()["value"] == 1.0


def test_increment_never_goes_negative(client, auth_headers, habit):
    log(client, auth_headers, habit, 1.0)
    assert log(client, auth_headers, habit, -5.0, mode="INCREMENT").json()["value"] == 0.0


def test_streak_written_on_log(client, auth_headers, habit):
    yesterday = (
        datetime.datetime.now(datetime.UTC).date() - datetime.timedelta(days=1)
    ).isoformat()
    log(client, auth_headers, habit, 5.0, day=yesterday)
    log(client, auth_headers, habit, 5.0)
    progress = client.get("/habits/me", headers=auth_headers).json()[0]
    assert progress["streak"] == 2


def test_progress_includes_publishing_type(client, auth_headers, habit):
    progress = client.get("/habits/me", headers=auth_headers).json()[0]
    assert progress["publishing_type"] == "PUBLIC"


def test_list_and_delete_logs(client, auth_headers, habit):
    created = log(client, auth_headers, habit, 5.0).json()
    listed = client.get(f"/habits/logs?template_id={habit}", headers=auth_headers)
    assert [row["id"] for row in listed.json()] == [created["id"]]
    deleted = client.delete(f"/habits/logs/{created['id']}", headers=auth_headers)
    assert deleted.status_code == 204
    assert client.get("/habits/me", headers=auth_headers).json()[0]["streak"] == 0


def test_cannot_delete_someone_elses_log(client, auth_headers, habit):
    created = log(client, auth_headers, habit, 5.0).json()
    other = client.post(
        "/auth/register",
        json={
            "email": "other_del@example.com",
            "username": "otherdel",
            "first_name": "O",
            "password": "password123",
        },
    ).json()["access_token"]
    response = client.delete(
        f"/habits/logs/{created['id']}", headers={"Authorization": f"Bearer {other}"}
    )
    assert response.status_code == 404


def test_streak_uses_local_today(client, auth_headers, habit, db):
    from app.models.users import User
    from app.utils.dates import local_today

    user = db.query(User).order_by(User.created_at.desc()).first()
    user.timezone = "Pacific/Kiritimati"
    db.commit()
    kiri_today = local_today("Pacific/Kiritimati").isoformat()
    log(client, auth_headers, habit, 5.0, day=kiri_today)
    assert client.get("/habits/me", headers=auth_headers).json()[0]["streak"] == 1


def test_profile_streak_is_zero_when_lapsed(client, auth_headers, habit, db):
    from app.models.habits.user_habits import UserHabit

    me = client.get("/users/me", headers=auth_headers).json()
    log(client, auth_headers, habit, 5.0)
    user_habit = db.query(UserHabit).filter(UserHabit.template_id == habit).one()
    user_habit.current_streak_count = 3
    user_habit.last_completed_period = (
        datetime.datetime.now(datetime.UTC).date() - datetime.timedelta(days=10)
    )
    db.commit()
    profile = client.get(f"/users/profile/{me['username']}", headers=auth_headers).json()
    streaks = [row["streak"] for row in profile["user_progress"]["PUBLIC"]]
    assert streaks == [0]
    assert client.get("/habits/me", headers=auth_headers).json()[0]["streak"] == 0
