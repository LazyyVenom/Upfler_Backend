from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from app.core.dependencies import get_current_user
# from app.configs.logger_config import logger
from app.db.database import get_db
from app.schemas.users import UserResponse, UserPatch, UserSearch, UserSearchRequest
from app.models.users import User
from app.models.avatars import Avatar

router = APIRouter(prefix="/users", tags=["Users"])

@router.get("/me", response_model=UserResponse)
def my_details(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = {
        "email" : user.email,
        "username" : user.username,
        "first_name" : user.first_name,
        "last_name" : user.last_name,
        "bio" : user.bio,
        "avatar_url" : "",
        "country_code" : user.country_code,
        "xp_points" : user.xp_points,
    }

    if user.avatar_id:
        avatar = db.query(Avatar).filter(Avatar.id == user.avatar_id).first()
        data["avatar_url"] = avatar.url if avatar else ""

    return data

@router.patch("/me", response_model=UserResponse)
def update_my_details(
    request: UserPatch,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if request.username and request.username != user.username and db.query(User).filter(User.username == request.username).first():
        raise HTTPException(400, "Username Already Exists")

    for field, value in request.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    db.commit()
    db.refresh(user)

    data = {
        "email": user.email,
        "username": user.username,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "bio": user.bio,
        "avatar_url": "",
        "country_code": user.country_code,
        "xp_points": user.xp_points,
    }
    if user.avatar_id:
        avatar = db.query(Avatar).filter(Avatar.id == user.avatar_id).first()
        data["avatar_url"] = avatar.url if avatar else ""

    return data

@router.get("", response_model=Page[UserSearch])
def fetch_users(request: UserSearchRequest, db: Session = Depends(get_db)):
    print(request)
    users = db.query(User)
    return paginate(users)