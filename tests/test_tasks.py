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
