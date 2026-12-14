from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.configs.config import settings
from app.core.dependencies import get_current_user, get_current_user_token
from app.core.observability import observability
from app.core.rate_limit import (
    LOGIN_ACCOUNT,
    LOGIN_IDENTIFIER_IP,
    LOGIN_IP,
    REFRESH_IP,
    REGISTER_IP,
    client_ip,
    limit_ip,
    limiter,
)
from app.core.security import run_bcrypt, token_digest, verify_password
from app.db.database import get_db
from app.models.users import User
from app.schemas.auth import (
    DeviceTokenRequest,
    RefreshTokenRequest,
    Token,
    TokenData,
    UserLogin,
    UserRegister,
)
from app.services.auth import (
    check_login,
    find_login_user,
    issue_device_session,
    issue_session,
    login_hash_for,
    logout,
    logout_all,
    register,
    rotate_refresh_token,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=Token, dependencies=[limit_ip(LOGIN_IP)])
async def login(user_in: UserLogin, request: Request, db: Session = Depends(get_db)):
    identifier = user_in.identifier.strip().lower()
    pair_key = token_digest(f"{identifier}\n{client_ip(request)}")
    await run_in_threadpool(limiter.hit, LOGIN_IDENTIFIER_IP, pair_key)
    user = await run_in_threadpool(find_login_user, db, user_in.identifier)
    account_key = str(user.id) if user is not None else token_digest(identifier)
    await run_in_threadpool(limiter.hit, LOGIN_ACCOUNT, account_key)
    password_ok = await run_bcrypt(verify_password, user_in.password, login_hash_for(user))
    user = check_login(user, password_ok)
    await run_in_threadpool(limiter.release, LOGIN_IDENTIFIER_IP, pair_key)
    await run_in_threadpool(limiter.release, LOGIN_ACCOUNT, account_key)
    return await run_in_threadpool(issue_session, db, user)


@router.post("/refresh-token", response_model=Token, dependencies=[limit_ip(REFRESH_IP)])
def refresh_token(request: RefreshTokenRequest, db: Session = Depends(get_db)):
    return rotate_refresh_token(db, request.refresh_token)


@router.post(
    "/logout", status_code=status.HTTP_204_NO_CONTENT, dependencies=[limit_ip(REFRESH_IP)]
)
def logout_session(request: RefreshTokenRequest, db: Session = Depends(get_db)):
    logout(db, request.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
def logout_everywhere(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    logout_all(db, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/device-token", response_model=Token, dependencies=[limit_ip(REFRESH_IP)])
def device_token(
    request: DeviceTokenRequest,
    user: User = Depends(get_current_user),
    token: TokenData = Depends(get_current_user_token),
    db: Session = Depends(get_db),
):
    return issue_device_session(db, user, request.client, token.auth_time, token.sid)


@router.post(
    "/register",
    response_model=Token,
    status_code=status.HTTP_201_CREATED,
    dependencies=[limit_ip(REGISTER_IP)],
)
def register_user(request: UserRegister, db: Session = Depends(get_db)):
    if not settings.EMAIL_SIGNUP_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email sign-up is disabled. Continue with Google.",
        )
    user = register(db, request)
    observability.capture("user_signed_up", str(user.id), {"method": "password"})
    return issue_session(db, user)
