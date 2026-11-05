from unittest.mock import MagicMock

import pytest

from app.core import error_tracking
from app.core.security import create_access_token

BOOM_PATH = "/_boom/{item_id}"


@pytest.fixture()
def mock_client(monkeypatch):
    mock = MagicMock()
    monkeypatch.setattr(error_tracking, "_client", mock)
    return mock


@pytest.fixture()
def boom_route(app):
    @app.get(BOOM_PATH)
    def boom(item_id: str):
        raise RuntimeError("boom")

    yield
    app.router.routes[:] = [r for r in app.router.routes if getattr(r, "path", "") != BOOM_PATH]


def test_disabled_when_key_empty(monkeypatch):
    monkeypatch.setattr(error_tracking, "_client", None)
    monkeypatch.setattr(error_tracking.settings, "POSTHOG_API_KEY", "")
    assert error_tracking.init_error_tracking() is None
    error_tracking.shutdown_error_tracking()


def test_500_captured_with_anonymous_id(client, mock_client, boom_route):
    response = client.get("/_boom/42")
    assert response.status_code == 500
    mock_client.capture_exception.assert_called_once()
    args, kwargs = mock_client.capture_exception.call_args
    assert isinstance(args[0], RuntimeError)
    assert kwargs["distinct_id"] == error_tracking.ANONYMOUS_DISTINCT_ID
    assert kwargs["properties"]["path"] == BOOM_PATH
    assert kwargs["properties"]["method"] == "GET"
    assert "environment" in kwargs["properties"]


def test_500_uses_user_id_from_token(client, mock_client, boom_route):
    token = create_access_token({"id": "user-123", "role": "user", "ver": 0})
    response = client.get("/_boom/1", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 500
    assert mock_client.capture_exception.call_args.kwargs["distinct_id"] == "user-123"


def test_capture_failure_does_not_break_response(client, mock_client, boom_route):
    mock_client.capture_exception.side_effect = RuntimeError("down")
    assert client.get("/_boom/1").status_code == 500


def test_404_and_422_not_captured(client, mock_client):
    assert client.get("/definitely-missing").status_code == 404
    assert client.post("/auth/login", json={}).status_code == 422
    mock_client.capture_exception.assert_not_called()
