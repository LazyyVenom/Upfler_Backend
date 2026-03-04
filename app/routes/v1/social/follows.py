from fastapi import APIRouter, HTTPException, Depends, Path, status
from app.models.follows import Follow
from sqlalchemy.orm import Session
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from app.db.database import get_db
from app.models.users import User
from app.core.dependencies import get_current_user
from app.schemas.social.follows import ShortFollowersResponse, ShortFollowingResponse
from app.utils.social_features_utils import (
    build_followers_query,
    build_following_query,
)

router = APIRouter(prefix="/users", tags=["Follows"])


@router.get("/me/followers", response_model=Page[ShortFollowersResponse])
def get_my_followers(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return paginate(build_followers_query(db, user.id, user.id))


@router.get("/{username}/followers", response_model=Page[ShortFollowersResponse])
def get_followers_by_username(
    username: str = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    target = db.query(User).filter(User.username == username).first()
    if not target:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User Not Found")
    return paginate(build_followers_query(db, target.id, user.id))


@router.get("/me/following", response_model=Page[ShortFollowingResponse])
def get_my_following(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return paginate(build_following_query(db, user.id, user.id))


@router.get("/{username}/following", response_model=Page[ShortFollowingResponse])
def get_following_by_username(
    username: str = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    target = db.query(User).filter(User.username == username).first()
    if not target:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User Not Found")
    return paginate(build_following_query(db, target.id, user.id))


@router.put("/me/following/{username}", status_code=status.HTTP_200_OK)
def follow_user(
    username: str = Path(),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    req_user = db.query(User).filter(User.username == username).first()
    if not req_user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User Not Found")
    if req_user.account_status in {"DELETED", "INACTIVE"}:
        raise HTTPException(status.HTTP_410_GONE, "User Inactive")

    if user.id == req_user.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Can't Follow Your Self")

    follow_exists = (
        db.query(Follow)
        .filter(Follow.follower_id == user.id, Follow.following_id == req_user.id)
        .first()
    )
    if follow_exists:
        return

    new_follow = Follow(follower_id=user.id, following_id=req_user.id)
    db.add(new_follow)
    db.commit()


@router.delete("/me/following/{username}", status_code=status.HTTP_204_NO_CONTENT)
def unfollow_user(
    username: str = Path(),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    req_user = db.query(User).filter(User.username == username).first()
    if not req_user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User Not Found")

    follow_exists = (
        db.query(Follow)
        .filter(Follow.follower_id == user.id, Follow.following_id == req_user.id)
        .first()
    )
    if not follow_exists:
        return

    db.delete(follow_exists)
    db.commit()
