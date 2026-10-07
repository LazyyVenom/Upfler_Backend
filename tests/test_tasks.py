def test_edit_task_fields(client, auth_headers):
    task_id = client.post("/tasks", json={"title": "old"}, headers=auth_headers).json()["id"]
    response = client.patch(
        f"/tasks/{task_id}",
        json={"title": "new", "publishing_type": "PUBLIC"},
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["title"] == "new"
    assert response.json()["publishing_type"] == "PUBLIC"
    assert response.json()["completed"] is False


def test_completed_at_set_and_cleared(client, auth_headers):
    task_id = client.post("/tasks", json={"title": "t"}, headers=auth_headers).json()["id"]
    done = client.patch(f"/tasks/{task_id}", json={"completed": True}, headers=auth_headers)
    assert done.json()["completed_at"] is not None
    undone = client.patch(f"/tasks/{task_id}", json={"completed": False}, headers=auth_headers)
    assert undone.json()["completed_at"] is None


def test_old_open_tasks_still_listed(client, auth_headers, db):
    import datetime

    from app.models.tasks import Task

    task_id = client.post("/tasks", json={"title": "old"}, headers=auth_headers).json()["id"]
    db.query(Task).filter(Task.id == task_id).update(
        {"created_at": datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=30)}
    )
    db.commit()
    ids = [t["id"] for t in client.get("/tasks/me", headers=auth_headers).json()["items"]]
    assert task_id in ids


def _register_headers(client):
    import uuid

    suffix = uuid.uuid4().hex[:8]
    response = client.post(
        "/auth/register",
        json={
            "email": f"{suffix}@example.com",
            "username": f"u{suffix}",
            "first_name": "Other",
            "last_name": "User",
            "password": "password123",
        },
    )
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_task_stats_counts(client, auth_headers):
    assert client.get("/tasks/me/stats", headers=auth_headers).json() == {
        "completed_total": 0,
        "open_total": 0,
    }
    ids = [
        client.post("/tasks", json={"title": f"t{i}"}, headers=auth_headers).json()["id"]
        for i in range(3)
    ]
    assert client.get("/tasks/me/stats", headers=auth_headers).json() == {
        "completed_total": 0,
        "open_total": 3,
    }
    client.patch(f"/tasks/{ids[0]}", json={"completed": True}, headers=auth_headers)
    client.patch(f"/tasks/{ids[1]}", json={"completed": True}, headers=auth_headers)
    assert client.get("/tasks/me/stats", headers=auth_headers).json() == {
        "completed_total": 2,
        "open_total": 1,
    }


def test_task_stats_excludes_other_users(client, auth_headers):
    other = _register_headers(client)
    other_id = client.post("/tasks", json={"title": "x"}, headers=other).json()["id"]
    client.patch(f"/tasks/{other_id}", json={"completed": True}, headers=other)
    client.post("/tasks", json={"title": "y"}, headers=other)
    client.post("/tasks", json={"title": "mine"}, headers=auth_headers)
    assert client.get("/tasks/me/stats", headers=auth_headers).json() == {
        "completed_total": 0,
        "open_total": 1,
    }


def test_task_stats_requires_auth(client):
    assert client.get("/tasks/me/stats").status_code == 401
