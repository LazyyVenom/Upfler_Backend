import datetime

from _clock import utc_today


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
    assert treats(client, auth_headers) == 5
    retake = client.post(
        "/habits",
        json={"template_id": habit, "target_value": 5.0, "target_type": "DAILY"},
        headers=auth_headers,
    )
    assert retake.status_code == 201
    log(client, auth_headers, habit, days_ago(0))
    assert xp(client, auth_headers) == 50
    assert treats(client, auth_headers) == 5 + 2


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
    assert treats(client, auth_headers) == 10 + 4 * 5
    rewards = complete_task(client, auth_headers, make_task(client, auth_headers)).json()["rewards"]
    assert (rewards["xp"], rewards["treats"], rewards["pet_xp"]) == (0, 0, 0)
    assert treats(client, auth_headers) == 10 + 4 * 5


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
    assert treats(client, auth_headers) == 20 + 6 * 5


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
    assert (
        client.post("/focus/sessions", json=focus_body(end), headers=auth_headers).status_code
        == 201
    )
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


def test_pet_xp_revoke_hits_the_pet_that_received_it(client, auth_headers, db):
    from sqlalchemy import text

    from app.db.seed import seed_pet_species
    from app.models.rewards import UserWallet
    from app.models.users import User

    seed_pet_species(db)
    first = client.get("/pets/me", headers=auth_headers).json()["pets"][0]
    user = db.query(User).order_by(User.created_at.desc()).first()
    db.query(UserWallet).filter(UserWallet.user_id == user.id).update({"treats": 3})
    db.commit()
    second = client.post("/pets", json={"species_id": "kitty"}, headers=auth_headers).json()
    task_id = make_task(client, auth_headers)
    complete_task(client, auth_headers, task_id)
    client.post(f"/pets/{second['id']}/primary", headers=auth_headers)
    db.execute(
        text("UPDATE user_pets SET xp = 40, wisdom_points = 2 WHERE id = :id"),
        {"id": second["id"]},
    )
    db.commit()
    client.patch(f"/tasks/{task_id}", json={"completed": False}, headers=auth_headers)
    pets = {p["id"]: p for p in client.get("/pets/me", headers=auth_headers).json()["pets"]}
    assert (pets[first["id"]]["xp"], pets[first["id"]]["wisdom_points"]) == (0, 0)
    assert (pets[second["id"]]["xp"], pets[second["id"]]["wisdom_points"]) == (40, 2)
    assert pets[first["id"]]["level"] == 1


def test_negative_pet_xp_drops_levels():
    from app.models.pets import UserPet
    from app.services.reward_effects import apply_pet_xp

    pet = UserPet(level=1, xp=90)
    apply_pet_xp(pet, 25)
    assert (pet.level, pet.xp) == (2, 15)
    apply_pet_xp(pet, -25)
    assert (pet.level, pet.xp) == (1, 90)
    pet = UserPet(level=3, xp=10)
    apply_pet_xp(pet, -500)
    assert (pet.level, pet.xp) == (1, 0)


def post_raw(client, method, url, headers, body):
    return client.request(
        method, url, content=body, headers={**headers, "Content-Type": "application/json"}
    )


def test_tracker_floats_reject_inf_and_nan(client, auth_headers):
    created = post_raw(
        client,
        "POST",
        "/progress-trackers",
        auth_headers,
        '{"title": "Fund", "target_value": Infinity}',
    )
    assert created.status_code == 422
    tracker = client.post(
        "/progress-trackers", json={"title": "Fund", "target_value": 100}, headers=auth_headers
    ).json()
    base = f"/progress-trackers/{tracker['id']}"
    assert (
        post_raw(client, "POST", f"{base}/entries", auth_headers, '{"amount": NaN}').status_code
        == 422
    )
    assert (
        post_raw(client, "PUT", f"{base}/value", auth_headers, '{"value": NaN}').status_code == 422
    )
    assert post_raw(client, "PATCH", base, auth_headers, '{"step": Infinity}').status_code == 422
    assert client.get("/progress-trackers", headers=auth_headers).json()[0]["current_value"] == 0


def test_patch_me_rejects_null_first_name_and_username(client, auth_headers):
    for field in ("first_name", "username"):
        response = client.patch("/users/me", json={field: None}, headers=auth_headers)
        assert response.status_code == 422, field
    me = client.get("/users/me", headers=auth_headers)
    assert me.status_code == 200
    assert me.json()["username"]


def test_get_me_survives_null_username(client, auth_headers, db):
    from app.models.users import User

    user = db.query(User).order_by(User.created_at.desc()).first()
    user.username = None
    db.commit()
    response = client.get("/users/me", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["username"] is None


def test_creating_completed_task_sets_completed_at_and_awards(client, auth_headers):
    response = client.post(
        "/tasks", json={"title": "done", "completed": True}, headers=auth_headers
    )
    assert response.status_code == 201
    body = response.json()
    assert body["completed_at"] is not None
    assert body["rewards"]["xp"] == 30
    assert xp(client, auth_headers) == 30
    open_task = client.post("/tasks", json={"title": "open"}, headers=auth_headers).json()
    assert open_task["completed_at"] is None
    assert open_task["rewards"] is None


def test_engines_hide_sql_parameters(app):
    from app.core.rate_limit import limiter
    from app.db.database import engine

    assert engine.hide_parameters is True
    assert limiter._db().hide_parameters is True
