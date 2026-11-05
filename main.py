from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi_pagination import add_pagination
from starlette.middleware.sessions import SessionMiddleware

from app.configs.config import settings
from app.configs.logger_config import logger
from app.core.error_tracking import (
    capture_server_error,
    init_error_tracking,
    shutdown_error_tracking,
)
from app.core.request_guards import json_safe, reject_unsafe_input
from app.core.telemetry import MetricsMiddleware, init_telemetry, shutdown_telemetry
from app.routes.v1 import (
    auth,
    avatars,
    bookmarks,
    categories,
    focus,
    goals,
    google_auth,
    leaderboards,
    learnings,
    notifications,
    pets,
    rewards,
    tasks,
    trackers,
    treasure,
    users,
    users_interests,
    xp,
)
from app.routes.v1.analysis import habits_stats
from app.routes.v1.bff import users_profile
from app.routes.v1.habits import habit_logs, templates, user_habits
from app.routes.v1.social import follows, posts


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_error_tracking()
    init_telemetry()
    try:
        yield
    finally:
        shutdown_telemetry()
        shutdown_error_tracking()


app = FastAPI(
    lifespan=lifespan,
    title="UpFler - API",
    version="0.1.0",
    dependencies=[Depends(reject_unsafe_input)],
)

app.add_middleware(MetricsMiddleware)

app.add_middleware(
    SessionMiddleware,
    secret_key=settings.SESSION_SECRET_KEY.get_secret_value(),
    https_only=not settings.DEBUG,
    same_site="lax",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": json_safe(exc.errors())},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    capture_server_error(request, exc)
    headers = {}
    origin = request.headers.get("origin")
    if origin and origin in settings.CORS_ORIGINS:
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


app.include_router(users.router)
app.include_router(avatars.router)
app.include_router(users_interests.router)
app.include_router(auth.router)
app.include_router(google_auth.router)
app.include_router(xp.router)
app.include_router(rewards.router)
app.include_router(tasks.router)
app.include_router(goals.router)
app.include_router(templates.router)
app.include_router(user_habits.router)
app.include_router(categories.router)
app.include_router(users_profile.router)
app.include_router(follows.router)
app.include_router(posts.router)
app.include_router(learnings.router)
app.include_router(habits_stats.router)
app.include_router(habit_logs.router)
app.include_router(focus.router)
app.include_router(notifications.router)
app.include_router(bookmarks.router)
app.include_router(trackers.router)
app.include_router(leaderboards.router)
app.include_router(treasure.router)
app.include_router(pets.router)

add_pagination(app)


@app.get("/")
def root():
    return {"message": "Welcome to UpFler API"}


@app.get("/health")
def health():
    return {"status": "ok"}
