def register(client, name):
    body = client.post(
        "/auth/register",
        json={
            "email": f"{name}@example.com",
            "username": name,
            "first_name": name,
            "password": "password123",
        },
    ).json()
    return {"Authorization": f"Bearer {body['access_token']}"}


def complete_tasks(client, headers, count, publishing_type="PUBLIC"):
    for index in range(count):
        task = client.post(
            "/tasks",
            json={"title": f"t{index}", "publishing_type": publishing_type},
            headers=headers,
        ).json()
        client.patch(f"/tasks/{task['id']}", json={"completed": True}, headers=headers)


def board(client, headers, **params):
    query = "&".join(f"{k}={v}" for k, v in params.items())
    return client.get(f"/leaderboards?{query}", headers=headers).json()


def test_weekly_xp_ranking(client):
    a = register(client, "lba")
    b = register(client, "lbb")
    complete_tasks(client, a, 3)
    complete_tasks(client, b, 1)
    body = board(client, a, category="XP", period="WEEK", size=100)
    names = [row["username"] for row in body["items"]]
    assert names.index("lba") < names.index("lbb")
    assert body["me"]["score"] == 90


def test_tasks_category_counts_completed_in_period(client):
    a = register(client, "lbtask")
    complete_tasks(client, a, 2)
    body = board(client, a, category="TASKS", period="MONTH")
    assert next(r for r in body["items"] if r["username"] == "lbtask")["score"] == 2


def test_following_scope_includes_self_and_followed_only(client):
    a = register(client, "lbfa")
    b = register(client, "lbfb")
    c = register(client, "lbfc")
    for headers in (a, b, c):
        complete_tasks(client, headers, 1)
    client.put("/users/me/following/lbfb", headers=a)
    names = {
        row["username"]
        for row in board(client, a, category="XP", period="ALL", scope="FOLLOWING")["items"]
    }
    assert names == {"lbfa", "lbfb"}


def test_zero_scores_excluded_and_me_null(client):
    a = register(client, "lbzero")
    body = board(client, a, category="LEARNINGS", period="WEEK", scope="FOLLOWING")
    assert body["items"] == []
    assert body["me"] is None


def test_deleted_users_excluded(client):
    a = register(client, "lbdel")
    viewer = register(client, "lbview")
    complete_tasks(client, a, 1)
    client.request("DELETE", "/users/me", json={"current_password": "password123"}, headers=a)
    names = [row["username"] for row in board(client, viewer, category="XP", period="ALL")["items"]]
    assert not any(name.startswith("lbdel") or name.startswith("deleted_") for name in names)


def test_invalid_category_422(client):
    a = register(client, "lbbad")
    assert client.get("/leaderboards?category=COINS", headers=a).status_code == 422


def test_huge_page_is_422(client):
    viewer = register(client, "lbpage")
    assert client.get("/leaderboards?page=99999999999999999999", headers=viewer).status_code == 422


def _streak_habit(client, db, headers, fixtures, username, streak, days_ago, publishing):
    import datetime

    from _clock import utc_today

    from app.models.habits.user_habits import UserHabit
    from app.models.users import User

    template = client.post(
        "/habits/templates",
        json={
            "category_id": str(fixtures["category"].id),
            "name": f"S{streak}{publishing}",
            "unit_id": str(fixtures["unit"].id),
        },
        headers=headers,
    ).json()["id"]
    client.post(
        "/habits",
        json={"template_id": template, "target_value": 1, "publishing_type": publishing},
        headers=headers,
    )
    user_id = db.query(User.id).filter(User.username == username).scalar()
    db.query(UserHabit).filter(
        UserHabit.user_id == user_id, UserHabit.template_id == template
    ).update(
        {
            "current_streak_count": streak,
            "last_completed_period": utc_today() - datetime.timedelta(days=days_ago),
        }
    )
    db.commit()


def test_streak_board_uses_effective_public_streaks(client, db, habit_fixtures):
    fresh = register(client, "lbstfresh")
    stale = register(client, "lbststale")
    _streak_habit(client, db, fresh, habit_fixtures, "lbstfresh", 3, 1, "PUBLIC")
    _streak_habit(client, db, fresh, habit_fixtures, "lbstfresh", 40, 0, "PRIVATE")
    _streak_habit(client, db, stale, habit_fixtures, "lbststale", 12, 10, "PUBLIC")
    scores = {
        row["username"]: row["score"]
        for row in board(client, fresh, category="STREAKS", period="ALL", size=100)["items"]
    }
    assert scores.get("lbstfresh") == 3
    assert "lbststale" not in scores


def test_task_and_learning_boards_count_public_items_only(client):
    a = register(client, "lbpriv")
    complete_tasks(client, a, 1)
    complete_tasks(client, a, 2, "PRIVATE")
    complete_tasks(client, a, 3, "FRIENDS")
    for publishing_type in ("PUBLIC", "PRIVATE", "FRIENDS", "FRIENDS"):
        response = client.post(
            "/learnings",
            json={"title": f"l {publishing_type}", "publishing_type": publishing_type},
            headers=a,
        )
        assert response.status_code == 201, response.text
    assert board(client, a, category="TASKS", period="WEEK")["me"]["score"] == 1
    assert board(client, a, category="LEARNINGS", period="WEEK")["me"]["score"] == 1
