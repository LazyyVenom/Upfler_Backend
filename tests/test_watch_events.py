import datetime
import uuid
from unittest.mock import MagicMock

import pytest
from test_focus import session_body

WATCH_EVENTS = {
    "habit_logged",
    "habit_log_undone",
    "task_created",
    "task_completed",
    "focus_session_started",
    "focus_session_completed",
    "habit_attached",
}


@pytest.fixture()
def posthog(monkeypatch):
    from app.core.observability import observability

    mock = MagicMock()
    monkeypatch.setattr(observability, "_client", mock)
    return mock


@pytest.fixture()
def watch_headers(client, auth_headers):
    response = client.post("/auth/device-token", json={"client": "watch"}, headers=auth_headers)
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def captured(mock):
    return [
        (call.args[0], call.kwargs)
        for call in mock.capture.call_args_list
        if call.args and call.args[0] in WATCH_EVENTS
    ]


def names(mock):
    return [name for name, _ in captured(mock)]


def user_id(client, headers):
    from app.core.security import decode_access_token

    return decode_access_token(headers["Authorization"].split(" ", 1)[1])["sub"]


def log_body(template_id, value):
    return {
        "template_id": template_id,
        "value": value,
        "mode": "SET",
        "client_request_id": str(uuid.uuid4()),
        "date": datetime.datetime.now(datetime.UTC).date().isoformat(),
    }


def settings_body(template_id=None):
    return {
        "focus_minutes": 25,
        "short_break_minutes": 5,
        "long_break_minutes": 15,
        "long_break_interval": 4,
        "auto_log": True,
        "default_template_id": template_id,
    }


def test_phone_requests_emit_nothing(client, auth_headers, minutes_habit, posthog):
    client.post("/habits/logs", json=log_body(minutes_habit, 10), headers=auth_headers)
    task = client.post("/tasks", json={"title": "t"}, headers=auth_headers).json()
    client.patch(f"/tasks/{task['id']}", json={"completed": True}, headers=auth_headers)
    client.post("/focus/sessions", json=session_body(minutes_habit), headers=auth_headers)
    client.put("/focus/settings", json=settings_body(minutes_habit), headers=auth_headers)
    assert captured(posthog) == []


def test_watch_habit_log_and_undo(client, auth_headers, watch_headers, minutes_habit, posthog):
    from app.configs.config import settings

    body = log_body(minutes_habit, 10)
    assert client.post("/habits/logs", json=body, headers=watch_headers).status_code == 200
    assert client.post("/habits/logs", json=body, headers=watch_headers).status_code == 200
    undo = log_body(minutes_habit, 0)
    assert client.post("/habits/logs", json=undo, headers=watch_headers).status_code == 200
    events = captured(posthog)
    assert [name for name, _ in events] == ["habit_logged", "habit_log_undone"]
    for _, kwargs in events:
        assert kwargs["distinct_id"] == user_id(client, auth_headers)
        assert kwargs["properties"] == {
            "environment": settings.POSTHOG_ENVIRONMENT,
            "platform": "watch",
            "template_id": minutes_habit,
            "source": "watch",
        }


def test_watch_task_create_and_complete(client, watch_headers, posthog):
    task = client.post(
        "/tasks",
        json={"title": "w", "end_time": datetime.datetime.now(datetime.UTC).isoformat()},
        headers=watch_headers,
    ).json()
    for _ in range(2):
        response = client.patch(
            f"/tasks/{task['id']}", json={"completed": True}, headers=watch_headers
        )
        assert response.status_code == 200
    events = captured(posthog)
    assert [name for name, _ in events] == ["task_created", "task_completed"]
    assert events[0][1]["properties"]["has_due_date"] is True
    assert events[1][1]["properties"]["task_id"] == task["id"]
    assert all(kwargs["properties"]["platform"] == "watch" for _, kwargs in events)


def test_watch_focus_session(client, watch_headers, minutes_habit, posthog):
    body = {**session_body(minutes_habit, 600), "completed": False}
    assert client.post("/focus/sessions", json=body, headers=watch_headers).status_code == 201
    assert client.post("/focus/sessions", json=body, headers=watch_headers).status_code == 200
    events = dict(captured(posthog))
    assert list(events) == ["focus_session_started", "focus_session_completed"]
    started, completed = events["focus_session_started"], events["focus_session_completed"]
    assert started["properties"]["has_habit"] is True
    assert started["timestamp"] == datetime.datetime.fromisoformat(body["started_at"])
    assert completed["timestamp"] == datetime.datetime.fromisoformat(body["ended_at"])
    assert completed["properties"] == {
        "environment": completed["properties"]["environment"],
        "platform": "watch",
        "mode": "timer",
        "duration_min": 10,
        "early_stop": True,
        "has_habit": True,
    }


def test_watch_break_session_emits_nothing(client, watch_headers, posthog):
    body = {**session_body(), "mode": "SHORT_BREAK"}
    assert client.post("/focus/sessions", json=body, headers=watch_headers).status_code == 201
    assert captured(posthog) == []


def test_watch_focus_habit_attach(client, watch_headers, minutes_habit, posthog):
    for template_id in (minutes_habit, minutes_habit, None):
        response = client.put(
            "/focus/settings", json=settings_body(template_id), headers=watch_headers
        )
        assert response.status_code == 200
    events = captured(posthog)
    assert [name for name, _ in events] == ["habit_attached"]
    assert events[0][1]["properties"]["surface"] == "focus"
    assert events[0][1]["properties"]["template_id"] == minutes_habit


def test_forged_header_is_not_watch(client, auth_headers, minutes_habit, posthog):
    headers = {**auth_headers, "X-Client": "watch", "User-Agent": "UpflerWatch"}
    client.post("/habits/logs", json=log_body(minutes_habit, 5), headers=headers)
    assert captured(posthog) == []


def test_posthog_failure_does_not_break_watch_writes(client, watch_headers, posthog):
    posthog.capture.side_effect = RuntimeError("posthog down")
    assert client.post("/tasks", json={"title": "x"}, headers=watch_headers).status_code == 201
