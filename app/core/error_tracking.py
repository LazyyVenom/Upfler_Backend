from posthog import Posthog

from app.configs.config import settings
from app.configs.logger_config import logger
from app.core.security import ACCESS_TOKEN_TYPE, decode_token

ANONYMOUS_DISTINCT_ID = "backend-anonymous"

_client: Posthog | None = None


def init_error_tracking() -> Posthog | None:
    global _client
    if _client is not None or not settings.POSTHOG_API_KEY:
        return _client
    try:
        _client = Posthog(
            settings.POSTHOG_API_KEY,
            host=settings.POSTHOG_HOST,
            enable_exception_autocapture=True,
            timeout=3,
            max_retries=1,
            super_properties={"environment": settings.POSTHOG_ENVIRONMENT},
        )
    except Exception:
        logger.exception("PostHog init failed")
        _client = None
    return _client


def shutdown_error_tracking() -> None:
    global _client
    client, _client = _client, None
    if client is None:
        return
    try:
        client.shutdown()
    except Exception:
        logger.exception("PostHog shutdown failed")


def _distinct_id(request) -> str:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() == "bearer" and token:
        try:
            payload = decode_token(token, ACCESS_TOKEN_TYPE)
        except Exception:
            payload = None
        if payload and payload.get("id"):
            return str(payload["id"])
    return ANONYMOUS_DISTINCT_ID


def _path_template(request) -> str:
    route = request.scope.get("route")
    return getattr(route, "path", None) or request.url.path


def capture_server_error(request, exc: BaseException) -> None:
    client = _client
    if client is None:
        return
    try:
        client.capture_exception(
            exc,
            distinct_id=_distinct_id(request),
            properties={
                "path": _path_template(request),
                "method": request.method,
                "environment": settings.POSTHOG_ENVIRONMENT,
            },
        )
    except Exception:
        logger.exception("PostHog capture failed")
