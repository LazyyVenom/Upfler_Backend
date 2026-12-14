import logging
from unittest.mock import MagicMock

import pytest
from opentelemetry.sdk._logs import LoggerProvider
from opentelemetry.sdk._logs.export import InMemoryLogExporter, SimpleLogRecordProcessor
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.resources import Resource

from app.core.observability import Observability, common, log_export, metrics, observability
from app.core.security import create_access_token

ROUTE = "/_obs/{item_id}"
BOOM_PATH = "/_boom/{item_id}"


@pytest.fixture()
def mock_client(monkeypatch):
    mock = MagicMock()
    monkeypatch.setattr(observability, "_client", mock)
    return mock


@pytest.fixture()
def reader(monkeypatch):
    reader = InMemoryMetricReader()
    provider = metrics.build_provider(Resource.create({}), [reader])
    monkeypatch.setattr(observability, "_instruments", metrics.build_instruments(provider))
    yield reader
    provider.shutdown()


@pytest.fixture()
def obs_routes(app):
    @app.get(ROUTE)
    def ok(item_id: str):
        return {"id": item_id}

    @app.get(BOOM_PATH)
    def boom(item_id: str):
        raise RuntimeError("boom")

    yield
    app.router.routes[:] = [
        r for r in app.router.routes if getattr(r, "path", "") not in (ROUTE, BOOM_PATH)
    ]


def _metrics(reader):
    data = reader.get_metrics_data()
    if data is None:
        return {}
    return {
        m.name: m for rm in data.resource_metrics for sm in rm.scope_metrics for m in sm.metrics
    }


def test_disabled_when_key_empty(monkeypatch):
    obs = Observability()
    monkeypatch.setattr(common.settings, "POSTHOG_API_KEY", "")
    obs.init()
    assert obs.enabled is False
    assert obs._client is None
    assert obs._meter_provider is None
    assert obs._logs.provider is None
    obs.capture_exception(RuntimeError("x"))
    obs.capture("evt", "u1")
    obs.shutdown()


def test_otel_flag_disables_only_logs_and_metrics(monkeypatch):
    obs = Observability()
    monkeypatch.setattr(common.settings, "POSTHOG_API_KEY", "phc_x")
    monkeypatch.setattr(common.settings, "POSTHOG_OTEL_ENABLED", False)
    obs.init()
    try:
        assert obs.enabled is True
        assert obs._client is not None
        assert obs._meter_provider is None
        assert obs._logs.provider is None
    finally:
        obs.shutdown()


def test_500_captured_with_anonymous_id(client, mock_client, obs_routes):
    assert client.get("/_boom/42").status_code == 500
    mock_client.capture_exception.assert_called_once()
    args, kwargs = mock_client.capture_exception.call_args
    assert isinstance(args[0], RuntimeError)
    assert kwargs["distinct_id"] == common.ANONYMOUS_DISTINCT_ID
    assert kwargs["properties"]["path"] == BOOM_PATH
    assert kwargs["properties"]["method"] == "GET"
    assert "environment" in kwargs["properties"]


def test_500_uses_user_id_from_token(client, mock_client, obs_routes):
    token = create_access_token("user-123", "family-1", 0)
    client.get("/_boom/1", headers={"Authorization": f"Bearer {token}"})
    assert mock_client.capture_exception.call_args.kwargs["distinct_id"] == "user-123"


def test_capture_failure_does_not_break_response(client, mock_client, obs_routes):
    mock_client.capture_exception.side_effect = RuntimeError("down")
    assert client.get("/_boom/1").status_code == 500


def test_404_and_422_not_captured(client, mock_client):
    assert client.get("/definitely-missing").status_code == 404
    assert client.post("/auth/login", json={}).status_code == 422
    mock_client.capture_exception.assert_not_called()


def test_capture_without_request_and_generic_event(mock_client):
    observability.capture_exception(ValueError("v"), properties={"job": "x"})
    kwargs = mock_client.capture_exception.call_args.kwargs
    assert kwargs["distinct_id"] == common.ANONYMOUS_DISTINCT_ID
    assert kwargs["properties"]["job"] == "x"
    observability.capture("thing_done", "u1", {"n": 1})
    mock_client.capture.assert_called_once()
    assert mock_client.capture.call_args.kwargs["distinct_id"] == "u1"


def test_middleware_records_route_template_and_status(client, reader, obs_routes):
    assert client.get("/_obs/abc123").status_code == 200
    assert client.get("/_obs/zzz999").status_code == 200
    recorded = _metrics(reader)
    points = recorded[metrics.DURATION_METRIC].data.data_points
    assert len(points) == 1
    assert points[0].count == 2
    assert dict(points[0].attributes) == {
        "http.request.method": "GET",
        "http.route": ROUTE,
        "http.response.status_code": 200,
    }
    assert list(points[0].explicit_bounds) == metrics.DURATION_BUCKETS
    assert recorded[metrics.REQUESTS_METRIC].data.data_points[0].value == 2
    assert metrics.ERRORS_METRIC not in recorded
    assert recorded[metrics.ACTIVE_METRIC].data.data_points[0].value == 0


def test_unknown_http_methods_share_one_metric_label(client, reader, obs_routes):
    assert metrics.method_label("PATCH") == "PATCH"
    assert metrics.method_label("BREW") == "OTHER"
    assert metrics.method_label("get") == "OTHER"
    client.request("FOO1", "/_obs/abc")
    client.request("FOO2", "/_obs/abc")
    recorded = _metrics(reader)
    methods = {
        point.attributes["http.request.method"]
        for point in recorded[metrics.REQUESTS_METRIC].data.data_points
    }
    assert methods == {"OTHER"}


def test_middleware_counts_server_errors(client, reader, obs_routes):
    assert client.get("/_boom/1").status_code == 500
    recorded = _metrics(reader)
    assert recorded[metrics.ERRORS_METRIC].data.data_points[0].value == 1
    point = recorded[metrics.DURATION_METRIC].data.data_points[0]
    assert point.attributes["http.response.status_code"] == 500


def test_middleware_skips_health_and_docs(client, reader):
    client.get("/health")
    client.get("/openapi.json")
    assert _metrics(reader) == {}


@pytest.fixture()
def exported():
    exporter = InMemoryLogExporter()
    provider = LoggerProvider()
    provider.add_log_record_processor(SimpleLogRecordProcessor(exporter))
    export = log_export.LogExport()
    export.attach(provider)
    yield export, exporter
    export.stop()


def test_log_handler_attached_once(exported):
    export, _ = exported
    export.attach(LoggerProvider())
    for target in log_export.handler_loggers():
        assert target.handlers.count(export.handler) == 1
    assert export.handler.level == logging.INFO
    handler = export.handler
    export.stop()
    for target in log_export.handler_loggers():
        assert handler not in target.handlers


def test_uvicorn_error_exported_once(exported, monkeypatch):
    _, exporter = exported
    uvicorn_logger = logging.getLogger("uvicorn")
    monkeypatch.setattr(uvicorn_logger, "level", logging.INFO)
    logging.getLogger("uvicorn.error").info("started")
    bodies = [r.log_record.body for r in exporter.get_finished_logs()]
    assert bodies.count("started") == 1


def test_excluded_loggers_not_exported(exported):
    _, exporter = exported
    for name in ("uvicorn.access", "opentelemetry.exporter", "urllib3.connectionpool", "posthog"):
        logging.getLogger(name).warning("noise")
    logging.getLogger("uvicorn.error").debug("debug")
    assert exporter.get_finished_logs() == ()


def test_unhandled_error_log_quotes_the_path(client, mock_client, obs_routes, caplog):
    with caplog.at_level(logging.ERROR, logger="my_fastapi_app"):
        assert client.get("/_boom/a%1B[31mred").status_code == 500
    messages = [record.getMessage() for record in caplog.records if "Unhandled" in record.msg]
    assert messages == ["Unhandled error on 'GET' '/_boom/a\\x1b[31mred'"]
