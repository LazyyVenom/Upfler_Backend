import secrets
import time
from typing import Annotated, Literal
from urllib.parse import urlencode

from authlib.integrations.starlette_client import OAuth, OAuthError
from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.configs.config import settings
from app.configs.logger_config import logger
from app.core.rate_limit import GOOGLE_IP, limit_ip
from app.db.database import get_db
from app.schemas.auth import GoogleCodeExchangeRequest, Token
from app.services.google_auth import create_google_code, exchange_google_code

router = APIRouter(prefix="/auth/google", tags=["Google Authentication"])

FLOWS_SESSION_KEY = "google_oauth_flows"
MAX_PENDING_FLOWS = 5
FLOW_TTL_SECONDS = 600
CODE_CHALLENGE_PATTERN = r"^[A-Za-z0-9_-]{43}$"

Platform = Literal["web", "mobile"]

oauth = OAuth()
oauth.register(
    name="google",
    client_id=settings.GOOGLE_OAUTH_CLIENT_ID,
    client_secret=settings.GOOGLE_OAUTH_CLIENT_SECRET.get_secret_value(),
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_kwargs={"scope": "openid email profile"},
)


def client_redirect(platform: str, **params: str) -> RedirectResponse:
    target = (
        settings.MOBILE_GOOGLE_REDIRECT if platform == "mobile" else settings.WEB_GOOGLE_REDIRECT
    )
    return RedirectResponse(url=f"{target}?{urlencode(params)}", status_code=status.HTTP_302_FOUND)


def _is_live_flow(flow: object, now: float) -> bool:
    return (
        isinstance(flow, dict)
        and flow.get("platform") in ("web", "mobile")
        and isinstance(flow.get("code_challenge"), str)
        and isinstance(flow.get("nonce"), str)
        and isinstance(flow.get("exp"), int | float)
        and flow["exp"] > now
    )


def _live_flows(request: Request, now: float) -> dict:
    flows = request.session.get(FLOWS_SESSION_KEY)
    if not isinstance(flows, dict):
        return {}
    return {state: flow for state, flow in flows.items() if _is_live_flow(flow, now)}


def _store_flows(request: Request, flows: dict) -> None:
    if flows:
        request.session[FLOWS_SESSION_KEY] = dict(list(flows.items())[-MAX_PENDING_FLOWS:])
    else:
        request.session.pop(FLOWS_SESSION_KEY, None)


def _pop_flow(request: Request) -> dict | None:
    state = request.query_params.get("state")
    if not state:
        return None
    now = time.time()
    flows = _live_flows(request, now)
    flow = flows.pop(state, None)
    _store_flows(request, flows)
    return flow


@router.get("/login", dependencies=[limit_ip(GOOGLE_IP)])
async def google_login(
    request: Request,
    platform: Platform,
    code_challenge: Annotated[str, Query(pattern=CODE_CHALLENGE_PATTERN)],
):
    state = secrets.token_urlsafe(24)
    nonce = secrets.token_urlsafe(16)
    rv = await oauth.google.create_authorization_url(
        settings.GOOGLE_REDIRECT_URL, state=state, nonce=nonce
    )
    now = time.time()
    flows = _live_flows(request, now)
    flows[state] = {
        "platform": platform,
        "code_challenge": code_challenge,
        "nonce": nonce,
        "exp": int(now) + FLOW_TTL_SECONDS,
    }
    _store_flows(request, flows)
    return RedirectResponse(rv["url"], status_code=status.HTTP_302_FOUND)


@router.get("/callback")
async def google_callback(request: Request, db: Session = Depends(get_db)):
    flow = _pop_flow(request)
    if flow is None:
        return client_redirect("web", error="session_expired")
    platform = flow["platform"]
    handle = flow["code_challenge"]

    error = request.query_params.get("error")
    if error:
        reason = "access_denied" if error == "access_denied" else "oauth_failed"
        return client_redirect(platform, error=reason, flow=handle)
    code = request.query_params.get("code")
    if not code:
        return client_redirect(platform, error="oauth_failed", flow=handle)

    try:
        token = await oauth.google.fetch_access_token(
            code=code, redirect_uri=settings.GOOGLE_REDIRECT_URL
        )
        user_info = await oauth.google.parse_id_token(token, nonce=flow["nonce"])
    except OAuthError as exc:
        logger.warning("Google OAuth token exchange failed")
        reason = "access_denied" if exc.error == "access_denied" else "oauth_failed"
        return client_redirect(platform, error=reason, flow=handle)
    except Exception:
        logger.exception("Google OAuth callback failed")
        return client_redirect(platform, error="oauth_failed", flow=handle)

    user_info = dict(user_info or {})
    if not user_info.get("sub"):
        return client_redirect(platform, error="oauth_failed", flow=handle)
    if not user_info.get("email"):
        return client_redirect(platform, error="no_email", flow=handle)
    if not user_info.get("email_verified"):
        return client_redirect(platform, error="email_not_verified", flow=handle)

    try:
        code = await run_in_threadpool(create_google_code, db, user_info, platform, handle)
    except Exception:
        logger.exception("Google sign-in code creation failed")
        return client_redirect(platform, error="oauth_failed", flow=handle)
    return client_redirect(platform, code=code, flow=handle)


@router.post("/exchange", response_model=Token, dependencies=[limit_ip(GOOGLE_IP)])
def google_exchange(body: GoogleCodeExchangeRequest, db: Session = Depends(get_db)):
    return exchange_google_code(db, body.code, body.code_verifier, body.username)
