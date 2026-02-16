from datetime import timedelta
from fastapi import Request, APIRouter
from fastapi.responses import RedirectResponse
from authlib.integrations.starlette_client import OAuth, OAuthError
from app.core.security import create_access_token
from app.configs.config import settings
from app.configs.logger_config import logger
import logging

router = APIRouter(prefix="/auth/google", tags=["Google Authentication"])

oauth = OAuth()
oauth.register(
    name="google",
    client_id=settings.GOOGLE_OAUTH_CLIENT_ID,
    client_secret=settings.GOOGLE_OAUTH_CLIENT_SECRET.get_secret_value(),
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_kwargs={
        "scope": "openid email profile"
    }
)

@router.get("")
async def auth_google(request: Request):
    return await oauth.google.authorize_redirect(request, redirect_uri=settings.GOOGLE_REDIRECT_URL)


@router.get("/callback")
async def google_callback(request: Request):
    try:
        token = await oauth.google.authorize_access_token(request)
        user_info = token.get("userinfo") or {}

        email = user_info.get("email")
        first_name = user_info.get("given_name")
        last_name = user_info.get("family_name")

        

        access_token = create_access_token()
        
        return {"access_token": access_token, "token": token}
    except Exception as e:
        logger.log(logging.ERROR, e)
        return {"error": str(e)}