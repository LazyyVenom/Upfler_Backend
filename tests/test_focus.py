import datetime
import itertools
import uuid

import pytest

from app.services.focus import minutes_to_unit_value


@pytest.mark.parametrize(
    "minutes,name,abbr,expected",
    [
        (25, "Minutes", "min", 25),
        (90, "Hours", "hr", 1.5),
        (3, "Hours", "h", 0.1),
        (25, "Sessions", None, 1),
        (2, "Seconds", "s", 120),
        (25, "Kilometers", "km", 1),
    ],
)
def test_minutes_to_unit_value(minutes, name, abbr, expected):
    assert minutes_to_unit_value(minutes, name, abbr) == expected


_session_slots = itertools.count()


def session_body(template_id=None, seconds=1500, client_id=None, log=True):
    end = datetime.datetime.now(datetime.UTC) - datetime.timedelta(hours=next(_session_slots) % 40)
    return {
        "kind": "TIMER",
        "mode": "FOCUS",
        "template_id": template_id,
        "planned_seconds": 1500,
        "duration_seconds": seconds,
        "started_at": (end - datetime.timedelta(seconds=seconds)).isoformat(),
        "ended_at": end.isoformat(),
        "completed": True,
        "log_to_habit": log,
        "client_session_id": client_id or str(uuid.uuid4()),
    }


def test_session_without_habit_is_stored_and_rewarded(client, auth_headers):
    response = client.post("/focus/sessions", json=session_body(), headers=auth_headers)
    assert response.status_code == 201
    assert response.json()["rewards"]["xp"] == 20


def test_duplicate_client_session_id_is_idempotent(client, auth_headers):
    body = session_body()
    first = client.post("/focus/sessions", json=body, headers=auth_headers)
    second = client.post("/focus/sessions", json=body, headers=auth_headers)
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    assert client.get("/xp/me", headers=auth_headers).json()["xp"] == 20


def test_sessions_increment_habit_log(client, auth_headers, minutes_habit):
    client.post("/focus/sessions", json=session_body(minutes_habit, 1500), headers=auth_headers)
    client.post("/focus/sessions", json=session_body(minutes_habit, 600), headers=auth_headers)
    rows = client.get(f"/habits/logs?template_id={minutes_habit}", headers=auth_headers).json()
    assert sum(row["value"] for row in rows) == 35


def test_delete_with_revert_subtracts_from_log(client, auth_headers, minutes_habit):
    created = client.post(
        "/focus/sessions", json=session_body(minutes_habit, 1500), headers=auth_headers
    ).json()
    client.delete(f"/focus/sessions/{created['id']}?revert_log=true", headers=auth_headers)
    rows = client.get(f"/habits/logs?template_id={minutes_habit}", headers=auth_headers).json()
    assert sum(row["value"] for row in rows) == 0


def test_short_session_gets_no_reward(client, auth_headers):
    response = client.post(
        "/focus/sessions", json=session_body(seconds=120), headers=auth_headers
    )
    assert response.json()["rewards"] is None


def test_break_mode_never_logs_or_rewards(client, auth_headers, minutes_habit):
    body = {**session_body(minutes_habit, 600), "mode": "SHORT_BREAK"}
    response = client.post("/focus/sessions", json=body, headers=auth_headers)
    assert response.json()["rewards"] is None
    rows = client.get(f"/habits/logs?template_id={minutes_habit}", headers=auth_headers).json()
    assert sum(row["value"] for row in rows) == 0


def test_stats_totals(client, auth_headers):
    client.post("/focus/sessions", json=session_body(seconds=1500), headers=auth_headers)
    client.post("/focus/sessions", json=session_body(seconds=600), headers=auth_headers)
    stats = client.get("/focus/stats", headers=auth_headers).json()
    assert stats["total_seconds"] == 2100
    assert stats["sessions_count"] == 2


def test_end_before_start_is_422(client, auth_headers):
    body = session_body()
    body["ended_at"], body["started_at"] = body["started_at"], body["ended_at"]
    assert client.post("/focus/sessions", json=body, headers=auth_headers).status_code == 422


def test_settings_defaults_and_update(client, auth_headers):
    assert client.get("/focus/settings", headers=auth_headers).json()["focus_minutes"] == 25
    body = {
        "focus_minutes": 50,
        "short_break_minutes": 10,
        "long_break_minutes": 20,
        "long_break_interval": 3,
        "auto_log": False,
    }
    assert client.put("/focus/settings", json=body, headers=auth_headers).status_code == 200
    assert client.get("/focus/settings", headers=auth_headers).json()["focus_minutes"] == 50
    assert (
        client.put(
            "/focus/settings", json={**body, "long_break_interval": 1}, headers=auth_headers
        ).status_code
        == 422
    )


def test_delete_unknown_session_is_404(client, auth_headers):
    response = client.delete(f"/focus/sessions/{uuid.uuid4()}", headers=auth_headers)
    assert response.status_code == 404


def test_delete_revokes_reward(client, auth_headers):
    created = client.post("/focus/sessions", json=session_body(), headers=auth_headers).json()
    client.delete(f"/focus/sessions/{created['id']}", headers=auth_headers)
    assert client.get("/xp/me", headers=auth_headers).json()["xp"] == 0


def test_unknown_template_is_404(client, auth_headers):
    response = client.post(
        "/focus/sessions", json=session_body(str(uuid.uuid4())), headers=auth_headers
    )
    assert response.status_code == 404


def test_template_not_taken_by_user_is_404(client, auth_headers, minutes_habit):
    suffix = uuid.uuid4().hex[:8]
    other = client.post(
        "/auth/register",
        json={
            "email": f"{suffix}@example.com",
            "username": f"u{suffix}",
            "first_name": "Other",
            "last_name": "User",
            "password": "password123",
        },
    ).json()
    headers = {"Authorization": f"Bearer {other['access_token']}"}
    response = client.post("/focus/sessions", json=session_body(minutes_habit), headers=headers)
    assert response.status_code == 404


def test_insert_conflict_returns_existing_session(client, auth_headers, monkeypatch):
    from app.services import focus

    body = session_body()
    first = client.post("/focus/sessions", json=body, headers=auth_headers)
    real = focus._existing
    calls = {"n": 0}

    def skip_first_lookup(db, user, client_id):
        calls["n"] += 1
        return None if calls["n"] == 1 else real(db, user, client_id)

    monkeypatch.setattr(focus, "_existing", skip_first_lookup)
    second = client.post("/focus/sessions", json=body, headers=auth_headers)
    assert calls["n"] == 2
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    assert second.json()["rewards"] is None
