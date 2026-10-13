from authlib.integrations.starlette_client import OAuth, OAuthError
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.configs.config import settings
from app.configs.logger_config import logger
from app.db.database import get_db
from app.schemas.auth import GoogleMobileLoginRequest, Token
from app.services.auth import (
    get_or_create_google_user,
    issue_tokens,
    verify_google_id_token,
)

router = APIRouter(prefix="/auth/google", tags=["Google Authentication"])

oauth = OAuth()
oauth.register(
    name="google",
    client_id=settings.GOOGLE_OAUTH_CLIENT_ID,
    client_secret=settings.GOOGLE_OAUTH_CLIENT_SECRET.get_secret_value(),
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_kwargs={"scope": "openid email profile"},
)


@router.get("")
async def auth_google(request: Request):
    return await oauth.google.authorize_redirect(request, redirect_uri=settings.GOOGLE_REDIRECT_URL)


@router.get("/callback")
async def google_callback(request: Request, db: Session = Depends(get_db)):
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
