import math
import threading
import time
from collections import deque
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status

from app.core.dependencies import get_current_user
from app.models.users import User

SWEEP_EVERY = 1000


@dataclass
class Rule:
    name: str
    limit: int
    window: int


LOGIN_IP = Rule("login-ip", 10, 60)
LOGIN_IDENTIFIER = Rule("login-identifier", 20, 3600)
REGISTER_IP = Rule("register-ip", 5, 3600)
REFRESH_IP = Rule("refresh-ip", 30, 60)
GOOGLE_IP = Rule("google-ip", 20, 60)
APPLE_IP = Rule("apple-ip", 20, 60)
SENSITIVE = Rule("sensitive", 5, 3600)
POSTS = Rule("posts", 20, 3600)
COMMENTS = Rule("comments", 60, 3600)
SOCIAL_TOGGLE = Rule("social-toggle", 120, 60)
REPORTS = Rule("reports", 30, 3600)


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
        self._hits: dict[str, tuple[int, deque]] = {}
        self._calls = 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
            self._calls = 0

    def _sweep(self, now: float) -> None:
        stale = [
            key for key, (window, hits) in self._hits.items() if not hits or hits[-1] <= now - window
        ]
        for key in stale:
            del self._hits[key]

    def _check(self, rule: Rule, subject: str, record: bool) -> None:
        if not self.enabled:
            return
        key = f"{rule.name}:{subject}"
        now = time.monotonic()
        with self._lock:
            self._calls += 1
            if self._calls % SWEEP_EVERY == 0:
                self._sweep(now)
            _, hits = self._hits.setdefault(key, (rule.window, deque()))
            while hits and hits[0] <= now - rule.window:
                hits.popleft()
            if len(hits) >= rule.limit:
                retry_after = max(1, math.ceil(hits[0] + rule.window - now))
                raise too_many_requests(retry_after)
            if record:
                hits.append(now)

    def hit(self, rule: Rule, subject: str) -> None:
        self._check(rule, subject, record=True)

    def peek(self, rule: Rule, subject: str) -> None:
        self._check(rule, subject, record=False)

    def record(self, rule: Rule, subject: str) -> None:
        if not self.enabled:
            return
        now = time.monotonic()
        with self._lock:
            self._hits.setdefault(f"{rule.name}:{subject}", (rule.window, deque()))[1].append(now)


limiter = RateLimiter()


def limit_ip(rule: Rule):
    def dependency(request: Request) -> None:
        limiter.hit(rule, client_ip(request))

    return Depends(dependency)


def limit_user(rule: Rule):
    def dependency(user: User = Depends(get_current_user)) -> None:
        limiter.hit(rule, str(user.id))

    return Depends(dependency)
