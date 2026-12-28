import math
import threading
import time
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import Engine, create_engine, text

from app.configs.config import settings
from app.core.dependencies import get_current_user
from app.models.users import User

SWEEP_EVERY = 1000
POOL_SIZE = 1
POOL_OVERFLOW = 2

_PRUNED = "ARRAY(SELECT h FROM unnest(r.hits) AS h WHERE h > :cutoff ORDER BY h)"
_UPSERT = f"""
INSERT INTO rate_limit_hits AS r (rule, subject, hits, expires_at)
VALUES (:rule, :subject, ARRAY[CAST(:now AS double precision)], :expires_at)
ON CONFLICT (rule, subject) DO UPDATE
SET hits = {_PRUNED} || CAST(:now AS double precision), expires_at = :expires_at
"""
HIT_SQL = text(
    _UPSERT
    + "WHERE (SELECT count(*) FROM unnest(r.hits) AS h WHERE h > :cutoff) < :limit\nRETURNING 1"
)
RECORD_SQL = text(_UPSERT)
STATUS_SQL = text(
    "SELECT count(h), min(h) FROM rate_limit_hits AS r, unnest(r.hits) AS h "
    "WHERE r.rule = :rule AND r.subject = :subject AND h > :cutoff"
)
SWEEP_SQL = text(
    "DELETE FROM rate_limit_hits WHERE (rule, subject) IN ("
    "SELECT rule, subject FROM rate_limit_hits WHERE expires_at < :now FOR UPDATE SKIP LOCKED)"
)
RELEASE_SQL = text(
    "UPDATE rate_limit_hits SET hits = hits[1:cardinality(hits) - 1] "
    "WHERE rule = :rule AND subject = :subject AND cardinality(hits) > 0"
)
RESET_SQL = text("DELETE FROM rate_limit_hits")


@dataclass
class Rule:
    name: str
    limit: int
    window: int


LOGIN_IP = Rule("login-ip", 10, 60)
LOGIN_IDENTIFIER_IP = Rule("login-identifier-ip", 10, 3600)
LOGIN_ACCOUNT = Rule("login-account", 100, 3600)
REGISTER_IP = Rule("register-ip", 5, 3600)
REFRESH_IP = Rule("refresh-ip", 30, 60)
GOOGLE_IP = Rule("google-ip", 20, 60)
APPLE_IP = Rule("apple-ip", 20, 60)
SENSITIVE = Rule("sensitive", 5, 3600)
POSTS = Rule("posts", 20, 3600)
COMMENTS = Rule("comments", 60, 3600)
SOCIAL_TOGGLE = Rule("social-toggle", 120, 60)
REPORTS = Rule("reports", 30, 3600)
LEARNINGS = Rule("learnings", 60, 3600)
HABIT_TEMPLATES = Rule("habit-templates", 30, 3600)
TRACKERS = Rule("trackers", 30, 3600)
AVATAR_SAVES = Rule("avatar-saves", 60, 3600)
SEO_RENDER_IP = Rule("seo-render-ip", 120, 60)
NEAR_SETUP = Rule("near-setup", 20, 3600)
NEAR_CITY_CHANGE = Rule("near-city-change", 2, 30 * 24 * 3600)
NEAR_CITY_SEARCH = Rule("near-city-search", 120, 60)
NEAR_LIST = Rule("near-list", 60, 60)


def too_many_requests(retry_after: int) -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        "Too many requests",
        headers={"Retry-After": str(retry_after)},
    )


def client_ip(request: Request) -> str:
    return request.client.host if request.client and request.client.host else "unknown"


class RateLimiter:
    def __init__(self) -> None:
        self.enabled = True
        self._lock = threading.Lock()
        self._engine: Engine | None = None
        self._calls = 0

    def _db(self) -> Engine:
        if self._engine is None:
            with self._lock:
                if self._engine is None:
                    self._engine = create_engine(
                        str(settings.DATABASE_URL),
                        pool_size=POOL_SIZE,
                        max_overflow=POOL_OVERFLOW,
                        pool_pre_ping=True,
                        hide_parameters=True,
                    )
        return self._engine

    def dispose(self) -> None:
        with self._lock:
            if self._engine is not None:
                self._engine.dispose()
                self._engine = None

    def reset(self) -> None:
        with self._db().begin() as conn:
            conn.execute(RESET_SQL)
        with self._lock:
            self._calls = 0

    def _due_sweep(self) -> bool:
        with self._lock:
            self._calls += 1
            return self._calls % SWEEP_EVERY == 0

    def _params(self, rule: Rule, subject: str) -> dict:
        now = time.time()
        return {
            "rule": rule.name,
            "subject": subject,
            "now": now,
            "cutoff": now - rule.window,
            "expires_at": now + rule.window,
            "limit": rule.limit,
        }

    def _check(self, conn, rule: Rule, params: dict) -> None:
        count, oldest = conn.execute(STATUS_SQL, params).one()
        if count >= rule.limit:
            raise too_many_requests(max(1, math.ceil(oldest + rule.window - params["now"])))

    def _write(self, statement, params: dict):
        with self._db().begin() as conn:
            result = conn.execute(statement, params)
            row = result.first() if result.returns_rows else None
        if self._due_sweep():
            with self._db().begin() as conn:
                conn.execute(SWEEP_SQL, params)
        return row

    def hit(self, rule: Rule, subject: str) -> None:
        if not self.enabled:
            return
        params = self._params(rule, subject)
        if self._write(HIT_SQL, params) is None:
            self.peek(rule, subject)
            raise too_many_requests(1)

    def release(self, rule: Rule, subject: str) -> None:
        if self.enabled:
            with self._db().begin() as conn:
                conn.execute(RELEASE_SQL, {"rule": rule.name, "subject": subject})

    def peek(self, rule: Rule, subject: str) -> None:
        if not self.enabled:
            return
        with self._db().connect() as conn:
            self._check(conn, rule, self._params(rule, subject))

    def record(self, rule: Rule, subject: str) -> None:
        if self.enabled:
            self._write(RECORD_SQL, self._params(rule, subject))


limiter = RateLimiter()


def limit_ip(rule: Rule):
    def dependency(request: Request) -> None:
        limiter.hit(rule, client_ip(request))

    return Depends(dependency)


def limit_user(rule: Rule):
    def dependency(user: User = Depends(get_current_user)) -> None:
        limiter.hit(rule, str(user.id))

    return Depends(dependency)
