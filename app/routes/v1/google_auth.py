from fastapi import Request, APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from authlib.integrations.starlette_client import OAuth, OAuthError
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.core.security import create_access_token, create_refresh_token
from app.configs.config import settings
# from app.configs.logger_config import logger
from app.utils.username_utils import generate_username, random_username
from app.db.database import get_db
from app.models.users import Users
from app.schemas.auth import Token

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
async def google_callback(request: Request, db: Session = Depends(get_db)):
    try:
        token = await oauth.google.authorize_access_token(request)
    except OAuthError:
        raise HTTPException(400, "Unable to Authorize Access Token")
    user_info = token.get("userinfo") or {}
    email = user_info.get("email")

    if not email:
        raise HTTPException(400, "No Email Found!")

    user = db.query(Users).filter(Users.email == email).first()

    if not user:
        first_name = user_info.get("given_name") or ""
        last_name = user_info.get("family_name") or ""
        username = random_username()

        # 3 Username Trying
        for _ in range(3):
            candidate_username = generate_username(first_name,last_name)
            if not db.query(Users).filter(Users.username == candidate_username).first():
                username = candidate_username
                break

        user = Users(
            first_name = first_name,
            last_name = last_name,
            username = username,
            email = email,
            email_verified = True
        )
        try:
            db.add(user)
            db.commit()
            db.refresh(user)

        except IntegrityError:
            db.rollback()
            raise HTTPException(status_code=400, detail="Registration failed! duplicate username")

    token_data = {"id": str(user.id), "role": user.account_type.value}
    access_token = create_access_token(token_data)
    refresh_token = create_refresh_token(token_data)

    redirect_url = f"{settings.FRONTEND_OAUTH_REDIRECT}?access_token={access_token}&refresh_token={refresh_token}"
    return RedirectResponse(url=redirect_url)