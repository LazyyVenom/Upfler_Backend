from app.models.follows import Follow
from sqlalchemy.orm import Session
from fastapi import APIRouter, HTTPException, Depends, Path, status
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from app.db.database import get_db
from app.models.users import User
from app.core.dependencies import get_current_user

router = APIRouter(prefix="/follows", tags=["Following Related Stuff"])


# @router.get("/followers", response_model=User)
# def get_user_followers(
#     db: Session = Depends(get_db),
#     user: User = Depends(get_current_user),
# ):
#     pass


@router.post("/{username}", status_code=status.HTTP_201_CREATED)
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

    follow_exisits = (
        db.query(Follow)
        .filter(Follow.follower_id == user.id, Follow.following_id == req_user.id)
        .first()
    )
    if follow_exisits:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Already Followed")

    new_follow = Follow(follower_id=user.id, following_id=req_user.id)
    db.add(new_follow)
    db.commit()
    return {"followed": username}


@router.delete("/{username}", status_code=status.HTTP_204_NO_CONTENT)
def unfollow_user(
    username: str = Path(),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    req_user = db.query(User).filter(User.username == username).first()
    if not req_user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User Not Found")
    if req_user.account_status in {"DELETED", "INACTIVE"}:
        raise HTTPException(status.HTTP_410_GONE, "User Inactive")

    follow_exisits = (
        db.query(Follow)
        .filter(Follow.follower_id == user.id, Follow.following_id == req_user.id)
        .first()
    )
    if not follow_exisits:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Followed")

    db.delete(follow_exisits)
    db.commit()
