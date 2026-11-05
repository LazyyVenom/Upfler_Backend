import logging
import time
from importlib.metadata import PackageNotFoundError, version

from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import MetricReader, PeriodicExportingMetricReader
from opentelemetry.sdk.metrics.view import ExplicitBucketHistogramAggregation, View
from opentelemetry.sdk.resources import Resource

from app.configs.config import settings

SERVICE_NAME = "upfler-api"
DURATION_METRIC = "http.server.request.duration"
REQUESTS_METRIC = "http.server.requests"
ERRORS_METRIC = "http.server.errors"
ACTIVE_METRIC = "http.server.active_requests"
DURATION_BUCKETS = [0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 0.25, 0.5, 0.75, 1, 2.5, 5, 10]
EXPORT_INTERVAL_MS = 30000
SKIPPED_PATHS = {"/docs", "/redoc", "/openapi.json", "/health"}
UNMATCHED_ROUTE = "unmatched"
HANDLER_LOGGERS = ("", "my_fastapi_app", "uvicorn", "uvicorn.error", "uvicorn.access")
EXCLUDED_LOGGER_PREFIXES = ("opentelemetry", "urllib3", "requests")

_logger_provider: LoggerProvider | None = None
_meter_provider: MeterProvider | None = None
_log_handler: logging.Handler | None = None
_instruments: dict | None = None


class _ExporterNoiseFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return not record.name.startswith(EXCLUDED_LOGGER_PREFIXES)


def _service_version() -> str | None:
    try:
        return version("UpFler-Backend")
    except PackageNotFoundError:
        return None


def _resource() -> Resource:
    attributes = {
        "service.name": SERVICE_NAME,
        "deployment.environment": settings.POSTHOG_ENVIRONMENT,
    }
    service_version = _service_version()
    if service_version:
        attributes["service.version"] = service_version
    return Resource.create(attributes)


def _endpoint(path: str) -> str:
    return f"{settings.POSTHOG_HOST.rstrip('/')}/i/v1/{path}"


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {settings.POSTHOG_API_KEY}"}


def is_enabled() -> bool:
    return bool(settings.POSTHOG_API_KEY) and settings.POSTHOG_OTEL_ENABLED


def build_meter_provider(resource: Resource, readers: list[MetricReader]) -> MeterProvider:
    view = View(
        instrument_name=DURATION_METRIC,
        aggregation=ExplicitBucketHistogramAggregation(DURATION_BUCKETS),
    )
    return MeterProvider(resource=resource, metric_readers=readers, views=[view])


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


def set_instruments(instruments: dict | None) -> None:
    global _instruments
    _instruments = instruments


def attach_log_handler(provider: LoggerProvider) -> logging.Handler:
    global _log_handler
    if _log_handler is None:
        handler = LoggingHandler(level=logging.INFO, logger_provider=provider)
        handler.addFilter(_ExporterNoiseFilter())
        _log_handler = handler
    for name in HANDLER_LOGGERS:
        target = logging.getLogger(name)
        if _log_handler not in target.handlers:
            target.addHandler(_log_handler)
    return _log_handler


def detach_log_handler() -> None:
    global _log_handler
    handler, _log_handler = _log_handler, None
    if handler is None:
        return
    for name in HANDLER_LOGGERS:
        logging.getLogger(name).removeHandler(handler)


def init_telemetry() -> None:
    global _logger_provider, _meter_provider
    if not is_enabled() or _logger_provider is not None:
        return
    try:
        resource = _resource()
        logger_provider = LoggerProvider(resource=resource)
        logger_provider.add_log_record_processor(
            BatchLogRecordProcessor(
                OTLPLogExporter(endpoint=_endpoint("logs"), headers=_headers(), timeout=5)
            )
        )
        reader = PeriodicExportingMetricReader(
            OTLPMetricExporter(endpoint=_endpoint("metrics"), headers=_headers(), timeout=5),
            export_interval_millis=EXPORT_INTERVAL_MS,
        )
        meter_provider = build_meter_provider(resource, [reader])
        _logger_provider = logger_provider
        _meter_provider = meter_provider
        attach_log_handler(logger_provider)
        set_instruments(build_instruments(meter_provider))
    except Exception:
        logging.getLogger("my_fastapi_app").exception("Telemetry init failed")
        shutdown_telemetry()


def shutdown_telemetry() -> None:
    global _logger_provider, _meter_provider
    detach_log_handler()
    set_instruments(None)
    logger_provider, _logger_provider = _logger_provider, None
    meter_provider, _meter_provider = _meter_provider, None
    for provider in (logger_provider, meter_provider):
        if provider is None:
            continue
        try:
            provider.shutdown()
        except Exception:
            logging.getLogger("my_fastapi_app").exception("Telemetry shutdown failed")


class MetricsMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        instruments = _instruments
        if scope["type"] != "http" or instruments is None or scope["path"] in SKIPPED_PATHS:
            await self.app(scope, receive, send)
            return

        method = scope["method"]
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


def _record(instruments: dict, scope, method: str, status_code: int, elapsed: float) -> None:
    try:
        route = getattr(scope.get("route"), "path", None) or UNMATCHED_ROUTE
        attributes = {
            "http.request.method": method,
            "http.route": route,
            "http.response.status_code": status_code,
        }
        instruments["active"].add(-1, {"http.request.method": method})
        instruments["duration"].record(elapsed, attributes)
        instruments["requests"].add(1, attributes)
        if status_code >= 500:
            instruments["errors"].add(1, attributes)
    except Exception:
        pass
