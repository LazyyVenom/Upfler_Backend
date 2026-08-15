
from fastapi import APIRouter, Depends, Query
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.models.users import User
from app.schemas.users import UserPatch, UserResponse, UserSearch
from app.services.users import search_users, serialize_user, update_user

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me", response_model=UserResponse)
def my_details(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return serialize_user(db, user)


@router.patch("/me", response_model=UserResponse)
def update_my_details(
    request: UserPatch,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return serialize_user(db, update_user(db, user, request))


@router.get("", response_model=Page[UserSearch])
def fetch_users(
    query: str | None = Query(None, min_length=1, max_length=25),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return paginate(search_users(db, query))
