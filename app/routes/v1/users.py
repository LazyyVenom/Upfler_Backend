from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from fastapi_pagination import Page, paginate
from app.core.dependencies import get_current_user
# from app.configs.logger_config import logger
from app.db.database import get_db
from app.schemas.users import UserResponse, UserPatch, UserSearch, UserSearchRequest
from app.models.users import Users
from app.models.avatars import Avatars

router = APIRouter(prefix="/users", tags=["Users"])

@router.get("/me", response_model=UserResponse)
def my_details(user: Users = Depends(get_current_user), db: Session = Depends(get_db)):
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
        avatar = db.query(Avatars).filter(Avatars.id == user.avatar_id).first()
        data["avatar_url"] = avatar.url if avatar else ""

    return data

@router.patch("/me", response_model=UserResponse)
def update_my_details(
    request: UserPatch,
    user: Users = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if request.username and request.username != user.username and db.query(Users).filter(Users.username == request.username).first():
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
        avatar = db.query(Avatars).filter(Avatars.id == user.avatar_id).first()
        data["avatar_url"] = avatar.url if avatar else ""

    return data

@router.get("", response_model=Page[UserSearch])
def fetch_users(request: UserSearchRequest, db: Session = Depends(get_db)):
    print(request)
    users = db.query(Users).all()
    return paginate(users)