from fastapi import HTTPException, status
from google.auth.exceptions import TransportError
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.configs.config import settings
from app.configs.logger_config import logger
from app.core.security import (
    create_access_token,
    create_google_mobile_code,
    create_refresh_token,
    hash_password,
    verify_password,
)
from app.models.users import AccountStatus, User
from app.schemas.auth import UserLogin, UserRegister
from app.services.users import allocate_username

GOOGLE_ISSUERS = ("accounts.google.com", "https://accounts.google.com")

INVALID_CREDENTIALS = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials"
)
INVALID_GOOGLE_TOKEN = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Google token"
)
GOOGLE_NOT_CONFIGURED = HTTPException(
    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
    detail="Google sign-in is not configured",
)
GOOGLE_UNAVAILABLE = HTTPException(
    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
    detail="Google sign-in is temporarily unavailable",
)
INACTIVE_ACCOUNT = HTTPException(
    status_code=status.HTTP_403_FORBIDDEN, detail="Account is not active"
)
ALREADY_REGISTERED = HTTPException(
    status_code=status.HTTP_409_CONFLICT,
    detail="Username or email already registered",
)


def issue_tokens(user: User) -> dict:
    payload = {
        "id": str(user.id),
        "role": user.account_type.value,
        "ver": user.token_version or 0,
    }
    return {
        "access_token": create_access_token(payload),
        "refresh_token": create_refresh_token(payload),
        "token_type": "bearer",
    }


def issue_google_mobile_code(user: User) -> str:
    return create_google_mobile_code({"id": str(user.id), "ver": user.token_version or 0})


def email_matches(email: str):
    return func.lower(User.email) == email.strip().lower()


def authenticate(db: Session, credentials: UserLogin) -> User:
    identifier = credentials.identifier.strip().lower()
    user = (
        db.query(User)
        .filter((User.username == identifier) | email_matches(identifier))
        .order_by(User.created_at)
        .first()
    )

    if not user or not user.password_hash:
        raise INVALID_CREDENTIALS

    if not verify_password(credentials.password, user.password_hash):
        raise INVALID_CREDENTIALS

    if user.account_status != AccountStatus.ACTIVE:
        raise INACTIVE_ACCOUNT

    return user


def get_active_user_by_id(db: Session, user_id: str | None, version: int = 0) -> User:
    user = db.query(User).filter(User.id == user_id).first()
    if not user or user.account_status != AccountStatus.ACTIVE or user.token_version != version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token"
        )
    return user


def register(db: Session, request: UserRegister) -> User:
    existing = (
        db.query(User.id)
        .filter((User.username == request.username) | email_matches(request.email))
        .first()
    )
    if existing:
        raise ALREADY_REGISTERED

    user = User(
        email=request.email,
        username=request.username,
        first_name=request.first_name,
        last_name=request.last_name,
        password_hash=hash_password(request.password),
    )

    try:
        db.add(user)
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise ALREADY_REGISTERED from None

    return user


def get_or_create_google_user(db: Session, user_info: dict) -> User:
    email = user_info["email"].strip().lower()

    user = db.query(User).filter(email_matches(email)).order_by(User.created_at).first()

    if user:
        if user.account_status != AccountStatus.ACTIVE:
            raise INACTIVE_ACCOUNT
        if not user.email_verified:
            user.password_hash = None
            user.email_verified = True
            user.token_version = (user.token_version or 0) + 1
            db.commit()
        return user

    first_name = user_info.get("given_name") or "User"
    last_name = user_info.get("family_name") or ""

    user = User(
        first_name=first_name,
        last_name=last_name,
        username=allocate_username(db, first_name, last_name),
        email=email,
        email_verified=True,
    )

    try:
        db.add(user)
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Could not create account") from None

    return user


def verify_google_id_token(raw_token: str) -> dict:
    client_ids = settings.google_mobile_client_ids
    if not client_ids:
        raise GOOGLE_NOT_CONFIGURED

    try:
        claims = id_token.verify_oauth2_token(raw_token, google_requests.Request(), audience=None)
    except TransportError:
        logger.warning("Google certificate fetch failed")
        raise GOOGLE_UNAVAILABLE from None
    except ValueError:
        raise INVALID_GOOGLE_TOKEN from None

    if claims.get("aud") not in client_ids or claims.get("iss") not in GOOGLE_ISSUERS:
        raise INVALID_GOOGLE_TOKEN

    if not claims.get("email"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No email found")

    if not claims.get("email_verified"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Google account email is not verified")

    return claims
