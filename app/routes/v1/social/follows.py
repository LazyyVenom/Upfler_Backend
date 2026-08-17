from fastapi import APIRouter, Depends, Path, status
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.models.users import User
from app.schemas.social.follows import (
    ShortFollowersResponse,
    ShortFollowingResponse,
    SuggestedUserResponse,
)
from app.services.social import (
    build_followers_query,
    build_following_query,
    build_suggested_users_query,
    follow_user,
    unfollow_user,
)
from app.services.users import get_user_by_username

router = APIRouter(prefix="/users", tags=["Follows"])


@router.get("/suggested", response_model=Page[SuggestedUserResponse])
def get_suggested_users(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return paginate(build_suggested_users_query(db, user.id))


@router.get("/me/followers", response_model=Page[ShortFollowersResponse])
def get_my_followers(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    return paginate(build_followers_query(db, user.id, user.id))


@router.get("/{username}/followers", response_model=Page[ShortFollowersResponse])
def get_followers_by_username(
    username: str = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    target = get_user_by_username(db, username)
    return paginate(build_followers_query(db, target.id, user.id))


@router.get("/me/following", response_model=Page[ShortFollowingResponse])
def get_my_following(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    return paginate(build_following_query(db, user.id, user.id))


@router.get("/{username}/following", response_model=Page[ShortFollowingResponse])
def get_following_by_username(
    username: str = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    target = get_user_by_username(db, username)
    return paginate(build_following_query(db, target.id, user.id))


@router.put("/me/following/{username}", status_code=status.HTTP_200_OK)
def follow(
    username: str = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    follow_user(db, user, username)


@router.delete("/me/following/{username}", status_code=status.HTTP_204_NO_CONTENT)
def unfollow(
    username: str = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    unfollow_user(db, user, username)
