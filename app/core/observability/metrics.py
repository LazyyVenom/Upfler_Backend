import time
from collections.abc import Callable

from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import MetricReader, PeriodicExportingMetricReader
from opentelemetry.sdk.metrics.view import ExplicitBucketHistogramAggregation, View
from opentelemetry.sdk.resources import Resource

from app.core.observability.common import (
    SERVICE_NAME,
    UNMATCHED_ROUTE,
    otlp_endpoint,
    otlp_headers,
    route_template,
)

DURATION_METRIC = "http.server.request.duration"
REQUESTS_METRIC = "http.server.requests"
ERRORS_METRIC = "http.server.errors"
ACTIVE_METRIC = "http.server.active_requests"
DURATION_BUCKETS = [0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 0.25, 0.5, 0.75, 1, 2.5, 5, 10]
EXPORT_INTERVAL_MS = 30000
SKIPPED_PATHS = {"/docs", "/redoc", "/openapi.json", "/health"}
KNOWN_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"})
OTHER_METHOD = "OTHER"


def method_label(method: str) -> str:
    return method if method in KNOWN_METHODS else OTHER_METHOD


def build_provider(resource: Resource, readers: list[MetricReader]) -> MeterProvider:
    view = View(
        instrument_name=DURATION_METRIC,
        aggregation=ExplicitBucketHistogramAggregation(DURATION_BUCKETS),
    )
    return MeterProvider(resource=resource, metric_readers=readers, views=[view])


def build_exporting_provider(resource: Resource) -> MeterProvider:
    reader = PeriodicExportingMetricReader(
        OTLPMetricExporter(endpoint=otlp_endpoint("metrics"), headers=otlp_headers(), timeout=5),
        export_interval_millis=EXPORT_INTERVAL_MS,
    )
    return build_provider(resource, [reader])


def build_instruments(provider: MeterProvider) -> dict:
    meter = provider.get_meter(SERVICE_NAME)
    return {
        "duration": meter.create_histogram(
            DURATION_METRIC, unit="s", description="HTTP server request duration"
        ),
        "requests": meter.create_counter(REQUESTS_METRIC, description="HTTP server requests"),
        "errors": meter.create_counter(ERRORS_METRIC, description="HTTP server 5xx responses"),
        "active": meter.create_up_down_counter(
            ACTIVE_METRIC, description="In-flight HTTP server requests"
        ),
    }


def _record(instruments: dict, scope, method: str, status_code: int, elapsed: float) -> None:
    try:
        attributes = {
            "http.request.method": method,
            "http.route": route_template(scope) or UNMATCHED_ROUTE,
            "http.response.status_code": status_code,
        }
        instruments["active"].add(-1, {"http.request.method": method})
        instruments["duration"].record(elapsed, attributes)
        instruments["requests"].add(1, attributes)
        if status_code >= 500:
            instruments["errors"].add(1, attributes)
    except Exception:
        pass


def make_middleware(get_instruments: Callable[[], dict | None]) -> type:
    class MetricsMiddleware:
        def __init__(self, app):
            self.app = app

        async def __call__(self, scope, receive, send):
            instruments = get_instruments()
            if scope["type"] != "http" or instruments is None or scope["path"] in SKIPPED_PATHS:
                await self.app(scope, receive, send)
                return

            method = method_label(scope["method"])
            status_code = 500
            start = time.perf_counter()
            try:
                instruments["active"].add(1, {"http.request.method": method})
            except Exception:
                instruments = None

            async def send_wrapper(message):
                nonlocal status_code
                if message["type"] == "http.response.start":
                    status_code = message["status"]
                await send(message)

            try:
                await self.app(scope, receive, send_wrapper)
            finally:
                if instruments is not None:
                    _record(instruments, scope, method, status_code, time.perf_counter() - start)

    return MetricsMiddleware
