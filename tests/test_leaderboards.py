def register(client, name):
    body = client.post(
        "/auth/register",
        json={"email": f"{name}@example.com", "username": name, "first_name": name, "password": "password123"},
    ).json()
    return {"Authorization": f"Bearer {body['access_token']}"}


def complete_tasks(client, headers, count):
    for index in range(count):
        task = client.post("/tasks", json={"title": f"t{index}"}, headers=headers).json()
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
    names = {row["username"] for row in board(client, a, category="XP", period="ALL", scope="FOLLOWING")["items"]}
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
    client.request("DELETE", "/users/me", json={"password": "password123"}, headers=a)
    names = [row["username"] for row in board(client, viewer, category="XP", period="ALL")["items"]]
    assert not any(name.startswith("lbdel") or name.startswith("deleted_") for name in names)


def test_invalid_category_422(client):
    a = register(client, "lbbad")
    assert client.get("/leaderboards?category=COINS", headers=a).status_code == 422


def test_huge_page_is_422(client):
    viewer = register(client, "lbpage")
    assert client.get("/leaderboards?page=99999999999999999999", headers=viewer).status_code == 422
