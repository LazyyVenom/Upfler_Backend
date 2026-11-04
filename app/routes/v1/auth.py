from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.configs.config import settings
from app.core.security import REFRESH_TOKEN_TYPE, decode_token
from app.db.database import get_db
from app.schemas.auth import RefreshTokenRequest, Token, UserLogin, UserRegister
from app.services.auth import (
    authenticate,
    get_active_user_by_id,
    issue_tokens,
    register,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=Token)
def login(user_in: UserLogin, db: Session = Depends(get_db)):
    return issue_tokens(authenticate(db, user_in))


@router.post("/refresh-token", response_model=Token)
def refresh_token(request: RefreshTokenRequest, db: Session = Depends(get_db)):
    payload = decode_token(request.refresh_token, REFRESH_TOKEN_TYPE)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token"
        )
    return issue_tokens(get_active_user_by_id(db, payload.get("id"), payload.get("ver", 0)))


@router.post("/register", response_model=Token, status_code=status.HTTP_201_CREATED)
def register_user(request: UserRegister, db: Session = Depends(get_db)):
    if not settings.EMAIL_SIGNUP_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email sign-up is disabled. Continue with Google.",
        )
    return issue_tokens(register(db, request))
