from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, get_current_user_token
from app.core.rate_limit import SENSITIVE, limit_user, limiter
from app.db.database import get_db
from app.models.users import User
from app.schemas.account import (
    AccountDelete,
    PasswordChange,
    SocialProfileResponse,
    SocialProfilesRequest,
    UsernameAvailability,
)
from app.schemas.auth import TokenData
from app.schemas.users import UserPatch, UserResponse, UserSearch
from app.services.account import (
    change_password,
    delete_account,
    replace_social_profiles,
    require_reauth,
)
from app.services.users import (
    changes_email,
    search_users,
    serialize_user,
    update_user,
    username_exists,
)
from app.utils.username import UsernameStr

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me", response_model=UserResponse)
def my_details(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return serialize_user(db, user)


@router.patch("/me", response_model=UserResponse)
def update_my_details(
    request: UserPatch,
    user: User = Depends(get_current_user),
    token: TokenData = Depends(get_current_user_token),
    db: Session = Depends(get_db),
):
    if changes_email(user, request):
        limiter.hit(SENSITIVE, str(user.id))
        require_reauth(user, request.current_password, token.auth_time)
    return serialize_user(db, update_user(db, user, request))


@router.get("", response_model=Page[UserSearch])
def fetch_users(
    query: str | None = Query(None, min_length=1, max_length=25),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return paginate(search_users(db, query, user.id))


@router.get("/username-available", response_model=UsernameAvailability)
def username_available(
    username: Annotated[UsernameStr, Query()],
    db: Session = Depends(get_db),
):
    return {"available": not username_exists(db, username)}


@router.put("/me/social-profiles", response_model=list[SocialProfileResponse])
def put_social_profiles(
    request: SocialProfilesRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return replace_social_profiles(db, user, request)


@router.post(
    "/me/password",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[limit_user(SENSITIVE)],
)
def update_password(
    request: PasswordChange,
    user: User = Depends(get_current_user),
    token: TokenData = Depends(get_current_user_token),
    db: Session = Depends(get_db),
):
    change_password(
        db, user, request.current_password, request.new_password, token.auth_time, token.sid
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/me", status_code=status.HTTP_204_NO_CONTENT, dependencies=[limit_user(SENSITIVE)]
)
def delete_my_account(
    request: AccountDelete | None = None,
    user: User = Depends(get_current_user),
    token: TokenData = Depends(get_current_user_token),
    db: Session = Depends(get_db),
):
    delete_account(db, user, request.current_password if request else None, token.auth_time)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
