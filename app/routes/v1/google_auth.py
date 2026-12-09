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

FLOW_SESSION_KEY = "google_oauth_flow"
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
    target = settings.MOBILE_GOOGLE_REDIRECT if platform == "mobile" else settings.WEB_GOOGLE_REDIRECT
    return RedirectResponse(url=f"{target}?{urlencode(params)}", status_code=status.HTTP_302_FOUND)


def _pop_flow(request: Request) -> dict | None:
    flow = request.session.pop(FLOW_SESSION_KEY, None)
    if not isinstance(flow, dict) or flow.get("platform") not in ("web", "mobile"):
        return None
    if not isinstance(flow.get("code_challenge"), str):
        return None
    return flow


@router.get("/login", dependencies=[limit_ip(GOOGLE_IP)])
async def google_login(
    request: Request,
    platform: Platform,
    code_challenge: Annotated[str, Query(pattern=CODE_CHALLENGE_PATTERN)],
):
    request.session[FLOW_SESSION_KEY] = {"platform": platform, "code_challenge": code_challenge}
    return await oauth.google.authorize_redirect(request, redirect_uri=settings.GOOGLE_REDIRECT_URL)


@router.get("/callback")
async def google_callback(request: Request, db: Session = Depends(get_db)):
    flow = _pop_flow(request)
    if flow is None:
        return client_redirect("web", error="session_expired")
    platform = flow["platform"]

    try:
        token = await oauth.google.authorize_access_token(request)
    except OAuthError as exc:
        logger.warning("Google OAuth token exchange failed")
        reason = "access_denied" if exc.error == "access_denied" else "oauth_failed"
        return client_redirect(platform, error=reason)
    except Exception:
        logger.exception("Google OAuth callback failed")
        return client_redirect(platform, error="oauth_failed")

    user_info = token.get("userinfo") or {}
    if not user_info.get("sub"):
        return client_redirect(platform, error="oauth_failed")
    if not user_info.get("email"):
        return client_redirect(platform, error="no_email")
    if not user_info.get("email_verified"):
        return client_redirect(platform, error="email_not_verified")

    try:
        code = await run_in_threadpool(
            create_google_code, db, dict(user_info), platform, flow["code_challenge"]
        )
    except Exception:
        logger.exception("Google sign-in code creation failed")
        return client_redirect(platform, error="oauth_failed")
    return client_redirect(platform, code=code)


@router.post("/exchange", response_model=Token, dependencies=[limit_ip(GOOGLE_IP)])
def google_exchange(body: GoogleCodeExchangeRequest, db: Session = Depends(get_db)):
    return exchange_google_code(db, body.code, body.code_verifier, body.username)
