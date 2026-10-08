def make(client, headers, **overrides):
    body = {"title": "Fund", "target_value": 1000, "unit_label": "₹", "unit_position": "prefix"}
    return client.post("/progress-trackers", json={**body, **overrides}, headers=headers)


def test_create_and_list(client, auth_headers):
    created = make(client, auth_headers)
    assert created.status_code == 201
    listed = client.get("/progress-trackers", headers=auth_headers).json()
    assert [t["id"] for t in listed] == [created.json()["id"]]


def test_new_user_has_no_demo_trackers(client, auth_headers):
    assert client.get("/progress-trackers", headers=auth_headers).json() == []


def test_entries_update_current_value(client, auth_headers):
    tracker = make(client, auth_headers).json()
    client.post(
        f"/progress-trackers/{tracker['id']}/entries", json={"amount": 250}, headers=auth_headers
    )
    updated = client.post(
        f"/progress-trackers/{tracker['id']}/entries", json={"amount": 100}, headers=auth_headers
    ).json()
    assert updated["current_value"] == 350


def test_set_value_stores_delta(client, auth_headers):
    tracker = make(client, auth_headers).json()
    client.put(
        f"/progress-trackers/{tracker['id']}/value", json={"value": 400}, headers=auth_headers
    )
    entries = client.get(f"/progress-trackers/{tracker['id']}/entries", headers=auth_headers).json()
    assert entries[0]["amount"] == 400


def test_delete_entry_reverses_amount(client, auth_headers):
    tracker = make(client, auth_headers).json()
    client.post(
        f"/progress-trackers/{tracker['id']}/entries", json={"amount": 300}, headers=auth_headers
    )
    entry = client.get(f"/progress-trackers/{tracker['id']}/entries", headers=auth_headers).json()[
        0
    ]
    after = client.delete(
        f"/progress-trackers/{tracker['id']}/entries/{entry['id']}", headers=auth_headers
    )
    assert after.status_code == 204
    assert client.get("/progress-trackers", headers=auth_headers).json()[0]["current_value"] == 0


def test_invalid_target_is_422(client, auth_headers):
    assert make(client, auth_headers, target_value=0).status_code == 422


def test_other_users_tracker_is_404(client, auth_headers):
    tracker = make(client, auth_headers).json()
    other = client.post(
        "/auth/register",
        json={
            "email": "trk@example.com",
            "username": "trkother",
            "first_name": "T",
            "password": "password123",
        },
    ).json()["access_token"]
    response = client.post(
        f"/progress-trackers/{tracker['id']}/entries",
        json={"amount": 1},
        headers={"Authorization": f"Bearer {other}"},
    )
    assert response.status_code == 404


def test_units_system_and_custom(client, auth_headers, db):
    from app.db.seed import seed_tracker_units

    seed_tracker_units(db)
    created = client.post(
        "/tracker-units",
        json={"label": "Pages", "value": "pg", "position": "suffix"},
        headers=auth_headers,
    )
    assert created.status_code == 201
    units = client.get("/tracker-units", headers=auth_headers).json()
    assert any(u["is_system"] for u in units)
    assert any(u["id"] == created.json()["id"] for u in units)
    system_id = next(u["id"] for u in units if u["is_system"])
    assert client.delete(f"/tracker-units/{system_id}", headers=auth_headers).status_code == 403
