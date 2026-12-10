import os
import socket
from importlib.metadata import PackageNotFoundError, version

from opentelemetry.sdk.resources import Resource

from app.configs.config import settings
from app.core.security import decode_access_token

SERVICE_NAME = "upfler-api"
ANONYMOUS_DISTINCT_ID = "backend-anonymous"
UNMATCHED_ROUTE = "unmatched"


def is_enabled() -> bool:
    return bool(settings.POSTHOG_API_KEY)


def is_otel_enabled() -> bool:
    return is_enabled() and settings.POSTHOG_OTEL_ENABLED


def otlp_endpoint(signal: str) -> str:
    return f"{settings.POSTHOG_HOST.rstrip('/')}/i/v1/{signal}"


def otlp_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {settings.POSTHOG_API_KEY}"}


def build_resource() -> Resource:
    attributes = {
        "service.name": SERVICE_NAME,
        "deployment.environment": settings.POSTHOG_ENVIRONMENT,
        "service.instance.id": f"{socket.gethostname()}-{os.getpid()}",
    }
    try:
        attributes["service.version"] = version("UpFler-Backend")
    except PackageNotFoundError:
        pass
    return Resource.create(attributes)


def route_template(scope) -> str | None:
    return getattr(scope.get("route"), "path", None)


def distinct_id(request) -> str:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() == "bearer" and token:
        try:
            payload = decode_access_token(token)
        except Exception:
            payload = None
        if payload and payload.get("sub"):
            return str(payload["sub"])
    return ANONYMOUS_DISTINCT_ID
