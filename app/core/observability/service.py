from datetime import datetime

from posthog import Posthog

from app.configs.config import settings
from app.configs.logger_config import logger
from app.core.observability import common
from app.core.observability.log_export import LogExport
from app.core.observability.metrics import (
    build_exporting_provider,
    build_instruments,
    make_middleware,
)


class Observability:
    def __init__(self) -> None:
        self._client: Posthog | None = None
        self._logs = LogExport()
        self._meter_provider = None
        self._instruments: dict | None = None
        self.metrics_middleware = make_middleware(lambda: self._instruments)

    @property
    def enabled(self) -> bool:
        return common.is_enabled()

    def init(self) -> None:
        if not self.enabled:
            return
        self._init_client()
        if common.is_otel_enabled():
            self._init_otel()

    def _init_client(self) -> None:
        if self._client is not None:
            return
        try:
            self._client = Posthog(
                settings.POSTHOG_API_KEY,
                host=settings.POSTHOG_HOST,
                enable_exception_autocapture=True,
                timeout=3,
                max_retries=1,
                super_properties={"environment": settings.POSTHOG_ENVIRONMENT},
            )
        except Exception:
            logger.exception("PostHog init failed")
            self._client = None

    def _init_otel(self) -> None:
        if self._meter_provider is not None:
            return
        try:
            resource = common.build_resource()
            self._meter_provider = build_exporting_provider(resource)
            self._instruments = build_instruments(self._meter_provider)
            self._logs.start(resource)
        except Exception:
            logger.exception("Telemetry init failed")
            self._stop_otel()

    def _stop_otel(self) -> None:
        self._instruments = None
        try:
            self._logs.stop()
        except Exception:
            logger.exception("Log export shutdown failed")
        provider, self._meter_provider = self._meter_provider, None
        if provider is not None:
            try:
                provider.shutdown()
            except Exception:
                logger.exception("Metrics shutdown failed")

    def shutdown(self) -> None:
        self._stop_otel()
        client, self._client = self._client, None
        if client is None:
            return
        try:
            client.shutdown()
        except Exception:
            logger.exception("PostHog shutdown failed")

    def capture_exception(
        self, exc: BaseException, request=None, properties: dict | None = None
    ) -> None:
        client = self._client
        if client is None:
            return
        merged = {"environment": settings.POSTHOG_ENVIRONMENT}
        distinct_id = common.ANONYMOUS_DISTINCT_ID
        try:
            if request is not None:
                distinct_id = common.distinct_id(request)
                merged["path"] = common.route_template(request.scope) or request.url.path
                merged["method"] = request.method
            merged.update(properties or {})
            client.capture_exception(exc, distinct_id=distinct_id, properties=merged)
        except Exception:
            logger.exception("PostHog capture failed")

    def capture(
        self,
        event: str,
        distinct_id: str,
        properties: dict | None = None,
        timestamp: datetime | None = None,
    ) -> None:
        client = self._client
        if client is None:
            return
        extra = {} if timestamp is None else {"timestamp": timestamp}
        try:
            client.capture(
                event,
                distinct_id=distinct_id,
                properties={"environment": settings.POSTHOG_ENVIRONMENT, **(properties or {})},
                **extra,
            )
        except Exception:
            logger.exception("PostHog capture failed")


observability = Observability()
