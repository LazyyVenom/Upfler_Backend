import logging

import pytest
from opentelemetry.sdk._logs import LoggerProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.resources import Resource

from app.core import telemetry

ROUTE = "/_tele/{item_id}"


@pytest.fixture()
def reader():
    reader = InMemoryMetricReader()
    provider = telemetry.build_meter_provider(Resource.create({}), [reader])
    telemetry.set_instruments(telemetry.build_instruments(provider))
    yield reader
    telemetry.set_instruments(None)
    provider.shutdown()


@pytest.fixture()
def tele_routes(app):
    @app.get(ROUTE)
    def ok(item_id: str):
        return {"id": item_id}

    @app.get("/_tele_boom")
    def boom():
        raise RuntimeError("boom")

    yield
    app.router.routes[:] = [
        r for r in app.router.routes if getattr(r, "path", "") not in (ROUTE, "/_tele_boom")
    ]


def _metrics(reader):
    data = reader.get_metrics_data()
    if data is None:
        return {}
    out = {}
    for rm in data.resource_metrics:
        for sm in rm.scope_metrics:
            for m in sm.metrics:
                out[m.name] = m
    return out


def test_disabled_when_key_empty(monkeypatch):
    monkeypatch.setattr(telemetry.settings, "POSTHOG_API_KEY", "")
    telemetry.init_telemetry()
    assert telemetry._logger_provider is None
    assert telemetry._meter_provider is None
    assert telemetry._instruments is None


def test_disabled_by_flag(monkeypatch):
    monkeypatch.setattr(telemetry.settings, "POSTHOG_API_KEY", "phc_x")
    monkeypatch.setattr(telemetry.settings, "POSTHOG_OTEL_ENABLED", False)
    telemetry.init_telemetry()
    assert telemetry._logger_provider is None


def test_middleware_records_route_template_and_status(client, reader, tele_routes):
    assert client.get("/_tele/abc123").status_code == 200
    assert client.get("/_tele/zzz999").status_code == 200
    metrics = _metrics(reader)
    histogram = metrics[telemetry.DURATION_METRIC].data.data_points
    assert len(histogram) == 1
    point = histogram[0]
    assert point.count == 2
    assert dict(point.attributes) == {
        "http.request.method": "GET",
        "http.route": ROUTE,
        "http.response.status_code": 200,
    }
    assert list(point.explicit_bounds) == telemetry.DURATION_BUCKETS
    assert metrics[telemetry.REQUESTS_METRIC].data.data_points[0].value == 2
    assert telemetry.ERRORS_METRIC not in metrics
    assert metrics[telemetry.ACTIVE_METRIC].data.data_points[0].value == 0


def test_middleware_counts_server_errors(client, reader, tele_routes):
    assert client.get("/_tele_boom").status_code == 500
    metrics = _metrics(reader)
    assert metrics[telemetry.ERRORS_METRIC].data.data_points[0].value == 1
    point = metrics[telemetry.DURATION_METRIC].data.data_points[0]
    assert point.attributes["http.response.status_code"] == 500


def test_middleware_skips_health_and_docs(client, reader):
    client.get("/health")
    client.get("/openapi.json")
    assert _metrics(reader) == {}


def test_log_handler_attached_once():
    provider = LoggerProvider()
    try:
        first = telemetry.attach_log_handler(provider)
        second = telemetry.attach_log_handler(provider)
        assert first is second
        for name in telemetry.HANDLER_LOGGERS:
            assert logging.getLogger(name).handlers.count(first) == 1
        assert first.level == logging.INFO
    finally:
        telemetry.detach_log_handler()
    for name in telemetry.HANDLER_LOGGERS:
        assert first not in logging.getLogger(name).handlers


def test_exporter_loggers_filtered():
    provider = LoggerProvider()
    try:
        handler = telemetry.attach_log_handler(provider)
        rec = logging.LogRecord("opentelemetry.exporter", logging.ERROR, "", 0, "x", None, None)
        assert not handler.filter(rec)
        rec = logging.LogRecord("my_fastapi_app", logging.INFO, "", 0, "x", None, None)
        assert handler.filter(rec)
    finally:
        telemetry.detach_log_handler()
