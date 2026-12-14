import datetime

from _clock import utc_today


def today():
    return utc_today().isoformat()


def make_task(client, headers, title="t"):
    return client.post("/tasks", json={"title": title}, headers=headers).json()["id"]


def xp(client, headers):
    return client.get("/xp/me", headers=headers).json()["xp"]


def treats(client, headers):
    return client.get("/wallet/me", headers=headers).json()["treats"]


def test_completing_task_awards_xp_and_treats(client, auth_headers):
    task_id = make_task(client, auth_headers)
    response = client.patch(f"/tasks/{task_id}", json={"completed": True}, headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["rewards"]["xp"] == 30
    assert xp(client, auth_headers) == 30
    assert treats(client, auth_headers) == 1


def test_double_complete_awards_once(client, auth_headers):
    task_id = make_task(client, auth_headers)
    client.patch(f"/tasks/{task_id}", json={"completed": True}, headers=auth_headers)
    second = client.patch(f"/tasks/{task_id}", json={"completed": True}, headers=auth_headers)
    assert second.json()["rewards"] is None
    assert xp(client, auth_headers) == 30


def test_uncomplete_revokes_and_recomplete_awards_once(client, auth_headers):
    task_id = make_task(client, auth_headers)
    client.patch(f"/tasks/{task_id}", json={"completed": True}, headers=auth_headers)
    client.patch(f"/tasks/{task_id}", json={"completed": False}, headers=auth_headers)
    assert xp(client, auth_headers) == 0
    client.patch(f"/tasks/{task_id}", json={"completed": True}, headers=auth_headers)
    assert xp(client, auth_headers) == 30


def test_revoke_after_spending_leaves_a_debt(client, auth_headers, db):
    from app.models.rewards import UserWallet
    from app.models.users import User

    task_id = make_task(client, auth_headers)
    client.patch(f"/tasks/{task_id}", json={"completed": True}, headers=auth_headers)
    user = db.query(User).order_by(User.created_at.desc()).first()
    db.query(UserWallet).filter(UserWallet.user_id == user.id).update({"treats": 0})
    db.commit()
    client.patch(f"/tasks/{task_id}", json={"completed": False}, headers=auth_headers)
    assert treats(client, auth_headers) == -1


def _spend_all(db, user_id):
    from app.models.rewards import UserWallet

    db.query(UserWallet).filter(UserWallet.user_id == user_id).update({"treats": 0})
    db.commit()


def _latest_user(db):
    from app.models.users import User

    return db.query(User).order_by(User.created_at.desc()).first()


def test_complete_spend_uncomplete_loop_cannot_farm_treats(client, auth_headers, db):
    from app.models.rewards import RewardEvent

    task_id = make_task(client, auth_headers)
    user = _latest_user(db)
    spent = 0
    for _ in range(5):
        client.patch(f"/tasks/{task_id}", json={"completed": True}, headers=auth_headers)
        spent += treats(client, auth_headers)
        _spend_all(db, user.id)
        client.patch(f"/tasks/{task_id}", json={"completed": False}, headers=auth_headers)
    assert spent == 1
    assert treats(client, auth_headers) == -1
    client.patch(f"/tasks/{task_id}", json={"completed": True}, headers=auth_headers)
    assert treats(client, auth_headers) == 0
    assert db.query(RewardEvent).filter(RewardEvent.user_id == user.id).count() == 1


def test_negative_wallet_cannot_spend(client, auth_headers, db):
    from fastapi import HTTPException

    from app.models.rewards import UserWallet
    from app.services.rewards import spend_treats

    user = _latest_user(db)
    client.get("/wallet/me", headers=auth_headers)
    db.query(UserWallet).filter(UserWallet.user_id == user.id).update({"treats": -3})
    db.commit()
    try:
        spend_treats(db, user.id, 1)
        raise AssertionError("spend should fail")
    except HTTPException as error:
        assert error.status_code == 409
    db.rollback()
    assert treats(client, auth_headers) == -3


def test_revoked_rewards_still_count_toward_daily_cap(client, auth_headers):
    for index in range(10):
        task_id = make_task(client, auth_headers, f"cap{index}")
        client.patch(f"/tasks/{task_id}", json={"completed": True}, headers=auth_headers)
        client.request("DELETE", f"/tasks/{task_id}", headers=auth_headers)
    fresh = make_task(client, auth_headers, "after the cap")
    response = client.patch(f"/tasks/{fresh}", json={"completed": True}, headers=auth_headers)
    assert response.json()["rewards"]["xp"] == 0
    assert response.json()["rewards"]["treats"] == 0


def test_recompleting_reactivates_the_same_event(client, auth_headers, db):
    from app.models.rewards import RewardEvent

    task_id = make_task(client, auth_headers)
    user = _latest_user(db)
    first = client.patch(f"/tasks/{task_id}", json={"completed": True}, headers=auth_headers)
    client.patch(f"/tasks/{task_id}", json={"completed": False}, headers=auth_headers)
    assert client.get("/rewards/me", headers=auth_headers).json() == []
    again = client.patch(f"/tasks/{task_id}", json={"completed": True}, headers=auth_headers)
    assert again.json()["rewards"]["xp"] == first.json()["rewards"]["xp"] == 30
    events = db.query(RewardEvent).filter(RewardEvent.user_id == user.id).all()
    assert len(events) == 1
    assert events[0].revoked_at is None
    assert xp(client, auth_headers) == 30


def test_habit_complete_awards_and_drop_below_target_revokes(client, auth_headers, habit):
    body = {"template_id": habit, "date": today()}
    done = client.post("/habits/logs", json={**body, "value": 5.0}, headers=auth_headers)
    assert done.json()["rewards"]["xp"] == 50
    client.post("/habits/logs", json={**body, "value": 1.0}, headers=auth_headers)
    assert xp(client, auth_headers) == 0


def test_streak_day_bonus_from_second_day(client, auth_headers, habit):
    yesterday = (utc_today() - datetime.timedelta(days=1)).isoformat()
    client.post(
        "/habits/logs",
        json={"template_id": habit, "date": yesterday, "value": 5.0},
        headers=auth_headers,
    )
    client.post(
        "/habits/logs",
        json={"template_id": habit, "date": today(), "value": 5.0},
        headers=auth_headers,
    )
    assert xp(client, auth_headers) == 50 + 50 + 20


def test_learning_create_awards_and_delete_revokes(client, auth_headers):
    created = client.post(
        "/learnings", json={"title": "x", "takeaway": "y"}, headers=auth_headers
    ).json()
    assert xp(client, auth_headers) == 40
    client.delete(f"/learnings/{created['id']}", headers=auth_headers)
    assert xp(client, auth_headers) == 0


def test_task_xp_daily_cap(client, auth_headers):
    for index in range(12):
        task_id = make_task(client, auth_headers, f"t{index}")
        client.patch(f"/tasks/{task_id}", json={"completed": True}, headers=auth_headers)
    assert xp(client, auth_headers) == 300


def test_xp_status_reports_progress_within_level(client, auth_headers, db):
    from app.models.users import User

    user = db.query(User).order_by(User.created_at.desc()).first()
    user.xp_points = 520
    db.commit()
    status = client.get("/xp/me", headers=auth_headers).json()
    assert status["xp_into_level"] == status["xp"] - status["current_level_xp"]
    assert status["xp_for_next_level"] == status["next_level_xp"] - status["current_level_xp"]
    assert status["is_max_level"] is False


def test_rewards_history(client, auth_headers):
    task_id = make_task(client, auth_headers)
    client.patch(f"/tasks/{task_id}", json={"completed": True}, headers=auth_headers)
    events = client.get("/rewards/me", headers=auth_headers).json()
    assert events[0]["source_type"] == "TASK_COMPLETE"


def test_revoke_twice_subtracts_once(client, auth_headers, db):
    from app.models.rewards import RewardSource
    from app.models.users import User
    from app.services.rewards import get_wallet, revoke

    task_id = make_task(client, auth_headers)
    client.patch(f"/tasks/{task_id}", json={"completed": True}, headers=auth_headers)
    other = make_task(client, auth_headers, "other")
    client.patch(f"/tasks/{other}", json={"completed": True}, headers=auth_headers)
    user = db.query(User).order_by(User.created_at.desc()).first()
    assert revoke(db, user, RewardSource.TASK_COMPLETE, task_id) is True
    assert revoke(db, user, RewardSource.TASK_COMPLETE, task_id) is False
    db.commit()
    assert user.xp_points == 30
    assert get_wallet(db, user.id).treats == 1 + 5


def test_concurrent_awards_do_not_lose_xp(client, auth_headers, db):
    from concurrent.futures import ThreadPoolExecutor

    ids = [make_task(client, auth_headers, f"c{i}") for i in range(6)]

    def complete(task_id):
        return client.patch(
            f"/tasks/{task_id}", json={"completed": True}, headers=auth_headers
        ).status_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        codes = list(pool.map(complete, ids))
    assert codes == [200] * 6
    assert xp(client, auth_headers) == 180
    assert treats(client, auth_headers) == 6 + 10


def test_null_xp_points_is_treated_as_zero(client, auth_headers, db):
    from app.models.users import User

    user = db.query(User).order_by(User.created_at.desc()).first()
    user.xp_points = None
    db.commit()
    task_id = make_task(client, auth_headers)
    response = client.patch(f"/tasks/{task_id}", json={"completed": True}, headers=auth_headers)
    assert response.status_code == 200
    assert xp(client, auth_headers) == 30


def test_partially_capped_award_scales_treats_and_pet_xp(client, auth_headers, db):
    from app.models.rewards import RewardSource
    from app.models.users import User
    from app.services.reward_rules import RewardBundle
    from app.services.rewards import award

    user = db.query(User).order_by(User.created_at.desc()).first()
    award(db, user, RewardSource.TASK_COMPLETE, "seed", RewardBundle(xp=290))
    summary = award(db, user, RewardSource.TASK_COMPLETE, "partial")
    db.commit()
    assert (summary.xp, summary.treats, summary.pet_xp) == (10, 0, 5)


def test_level_up_awards_five_treats_per_level(client, auth_headers):
    task_ids = [make_task(client, auth_headers, f"lv{index}") for index in range(4)]
    for task_id in task_ids:
        client.patch(f"/tasks/{task_id}", json={"completed": True}, headers=auth_headers)
    events = client.get("/rewards/me", headers=auth_headers).json()
    level_ups = {e["source_id"]: e for e in events if e["source_type"] == "LEVEL_UP"}
    assert set(level_ups) == {"2", "3"}
    assert all(e["treats"] == 5 and e["xp"] == 0 for e in level_ups.values())
    assert all("chest_tier" not in e for e in events)
    assert treats(client, auth_headers) == 4 + 10
    client.patch(f"/tasks/{task_ids[-1]}", json={"completed": False}, headers=auth_headers)
    assert treats(client, auth_headers) == 3 + 10
