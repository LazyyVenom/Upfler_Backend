from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi_pagination import add_pagination
from starlette.middleware.sessions import SessionMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.configs.config import Settings, settings
from app.configs.logger_config import logger
from app.core.http_guards import BodySizeLimitMiddleware, SecurityHeadersMiddleware
from app.core.observability import observability
from app.core.rate_limit import limiter
from app.core.request_guards import json_safe, reject_unsafe_input
from app.routes.v1 import (
    apple_auth,
    auth,
    avatars,
    bookmarks,
    categories,
    focus,
    goals,
    google_auth,
    leaderboards,
    learnings,
    moderation,
    near,
    notifications,
    pets,
    rewards,
    seo,
    tasks,
    trackers,
    users,
    users_interests,
    xp,
)
from app.routes.v1.analysis import habits_stats
from app.routes.v1.bff import users_profile
from app.routes.v1.habits import habit_logs, templates, user_habits
from app.routes.v1.social import comments, follows, posts


@asynccontextmanager
async def lifespan(_app: FastAPI):
    observability.init()
    try:
        yield
    finally:
        observability.shutdown()
        limiter.dispose()


ROUTERS = (
    users.router,
    avatars.router,
    users_interests.router,
    auth.router,
    google_auth.router,
    apple_auth.router,
    xp.router,
    rewards.router,
    tasks.router,
    goals.router,
    templates.router,
    user_habits.router,
    categories.router,
    users_profile.router,
    follows.router,
    posts.router,
    comments.router,
    learnings.router,
    habits_stats.router,
    habit_logs.router,
    focus.router,
    notifications.router,
    bookmarks.router,
    moderation.router,
    near.router,
    trackers.router,
    leaderboards.router,
    pets.router,
    seo.router,
)

SESSION_MAX_AGE_SECONDS = 600


def root():
    return {"message": "Welcome to UpFler API"}


def health():
    return {"status": "ok"}


def create_app(app_settings: Settings) -> FastAPI:
    docs_enabled = not app_settings.is_production
    application = FastAPI(
        lifespan=lifespan,
        title="UpFler - API",
        version="0.1.0",
        dependencies=[Depends(reject_unsafe_input)],
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )

    application.add_middleware(observability.metrics_middleware)
    application.add_middleware(
        SessionMiddleware,
        secret_key=app_settings.SESSION_SECRET_KEY.get_secret_value(),
        https_only=not app_settings.DEBUG,
        same_site="lax",
        max_age=SESSION_MAX_AGE_SECONDS,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
        max_age=86400,
    )
    application.add_middleware(BodySizeLimitMiddleware)
    application.add_middleware(TrustedHostMiddleware, allowed_hosts=app_settings.TRUSTED_HOSTS)
    application.add_middleware(SecurityHeadersMiddleware)

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={"detail": json_safe(exc.errors())},
        )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled error on %r %r", request.method, request.url.path)
        observability.capture_exception(exc, request)
        headers = {}
        origin = request.headers.get("origin")
        if origin and origin in app_settings.CORS_ORIGINS:
            headers = {
                "Access-Control-Allow-Origin": origin,
                "Access-Control-Allow-Credentials": "true",
                "Vary": "Origin",
            }
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error"},
            headers=headers,
        )

    for router in ROUTERS:
        application.include_router(router)

    add_pagination(application)
    application.add_api_route("/", root, methods=["GET"])
    application.add_api_route("/health", health, methods=["GET"])
    return application


app = create_app(settings)
