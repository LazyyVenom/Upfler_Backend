from urllib.parse import urlencode

from authlib.integrations.starlette_client import OAuth, OAuthError
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.configs.config import settings
from app.configs.logger_config import logger
from app.core.security import GOOGLE_MOBILE_CODE_TYPE, decode_token
from app.db.database import get_db
from app.schemas.auth import GoogleMobileCodeExchangeRequest, GoogleMobileLoginRequest, Token
from app.services.auth import (
    get_active_user_by_id,
    get_or_create_google_user,
    issue_google_mobile_code,
    issue_tokens,
    verify_google_id_token,
)

router = APIRouter(prefix="/auth/google", tags=["Google Authentication"])

MOBILE_PLATFORM = "mobile"
PLATFORM_SESSION_KEY = "google_oauth_platform"

oauth = OAuth()
oauth.register(
    name="google",
    client_id=settings.GOOGLE_OAUTH_CLIENT_ID,
    client_secret=settings.GOOGLE_OAUTH_CLIENT_SECRET.get_secret_value(),
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_kwargs={"scope": "openid email profile"},
)


def mobile_redirect(**params: str) -> RedirectResponse:
    return RedirectResponse(
        url=f"{settings.MOBILE_OAUTH_REDIRECT}?{urlencode(params)}",
        status_code=status.HTTP_302_FOUND,
    )


async def mobile_callback(request: Request, db: Session) -> RedirectResponse:
    try:
        token = await oauth.google.authorize_access_token(request)
    except OAuthError as exc:
        logger.warning("Google OAuth token exchange failed for mobile")
        reason = "access_denied" if exc.error == "access_denied" else "oauth_failed"
        return mobile_redirect(error=reason)
    except Exception:
        logger.exception("Google OAuth callback failed for mobile")
        return mobile_redirect(error="oauth_failed")

    user_info = token.get("userinfo") or {}

    if not user_info.get("email"):
        return mobile_redirect(error="no_email")

    if not user_info.get("email_verified"):
        return mobile_redirect(error="email_not_verified")

    try:
        user = get_or_create_google_user(db, user_info)
    except HTTPException as exc:
        reason = (
            "account_inactive" if exc.status_code == status.HTTP_403_FORBIDDEN else "oauth_failed"
        )
        return mobile_redirect(error=reason)
    except Exception:
        logger.exception("Google user lookup failed for mobile")
        return mobile_redirect(error="oauth_failed")

    return mobile_redirect(code=issue_google_mobile_code(user))


@router.get("")
async def auth_google(request: Request, platform: str | None = None):
    if platform == MOBILE_PLATFORM:
        request.session[PLATFORM_SESSION_KEY] = MOBILE_PLATFORM
    else:
        request.session.pop(PLATFORM_SESSION_KEY, None)
    return await oauth.google.authorize_redirect(request, redirect_uri=settings.GOOGLE_REDIRECT_URL)


@router.get("/callback")
async def google_callback(request: Request, db: Session = Depends(get_db)):
    if request.session.pop(PLATFORM_SESSION_KEY, None) == MOBILE_PLATFORM:
        return await mobile_callback(request, db)

    try:
        token = await oauth.google.authorize_access_token(request)
    except OAuthError:
        logger.warning("Google OAuth token exchange failed")
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Unable to authorize access token"
        ) from None

    user_info = token.get("userinfo") or {}

    if not user_info.get("email"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No email found")

    if not user_info.get("email_verified"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Google account email is not verified")

    tokens = issue_tokens(get_or_create_google_user(db, user_info))
    redirect_url = (
        f"{settings.FRONTEND_OAUTH_REDIRECT}"
        f"#access_token={tokens['access_token']}"
        f"&refresh_token={tokens['refresh_token']}"
    )
    return RedirectResponse(url=redirect_url)


@router.post("/mobile", response_model=Token)
def google_mobile_login(body: GoogleMobileLoginRequest, db: Session = Depends(get_db)):
    return issue_tokens(get_or_create_google_user(db, verify_google_id_token(body.id_token)))


@router.post("/mobile/exchange", response_model=Token)
def google_mobile_exchange(body: GoogleMobileCodeExchangeRequest, db: Session = Depends(get_db)):
    payload = decode_token(body.code, GOOGLE_MOBILE_CODE_TYPE)
    if not payload:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired code")
    try:
        user = get_active_user_by_id(db, payload.get("id"), payload.get("ver", 0))
    except HTTPException as exc:
        if exc.status_code != status.HTTP_401_UNAUTHORIZED:
            raise
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired code") from None
    return issue_tokens(user)
