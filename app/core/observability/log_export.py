import logging

from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.resources import Resource

from app.configs.logger_config import logger
from app.core.observability.common import otlp_endpoint, otlp_headers

EXCLUDED_LOGGER_PREFIXES = ("opentelemetry", "urllib3", "requests", "posthog", "uvicorn.access")
EXPORTED_FLAG = "_otel_exported"


class _ExportFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if record.name.startswith(EXCLUDED_LOGGER_PREFIXES):
            return False
        if getattr(record, EXPORTED_FLAG, False):
            return False
        setattr(record, EXPORTED_FLAG, True)
        return True


def handler_loggers() -> list[logging.Logger]:
    return [logging.getLogger(), logger, logging.getLogger("uvicorn")]


class LogExport:
    def __init__(self) -> None:
        self.provider: LoggerProvider | None = None
        self.handler: logging.Handler | None = None

    def start(self, resource: Resource) -> None:
        provider = LoggerProvider(resource=resource)
        provider.add_log_record_processor(
            BatchLogRecordProcessor(
                OTLPLogExporter(endpoint=otlp_endpoint("logs"), headers=otlp_headers(), timeout=5)
            )
        )
        self.provider = provider
        self.attach(provider)

    def attach(self, provider: LoggerProvider) -> logging.Handler:
        if self.handler is None:
            handler = LoggingHandler(level=logging.INFO, logger_provider=provider)
            handler.addFilter(_ExportFilter())
            self.handler = handler
        for target in handler_loggers():
            if self.handler not in target.handlers:
                target.addHandler(self.handler)
        return self.handler

    def stop(self) -> None:
        handler, self.handler = self.handler, None
        if handler is not None:
            for target in handler_loggers():
                target.removeHandler(handler)
        provider, self.provider = self.provider, None
        if provider is not None:
            provider.shutdown()
