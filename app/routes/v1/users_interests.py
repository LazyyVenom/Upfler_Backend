from uuid import UUID

from fastapi import APIRouter, Depends, Path, status
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.models.users import User
from app.schemas.categories import CategoriesResponse
from app.services.categories import (
    add_user_interest,
    list_user_interests,
    remove_user_interest,
)

router = APIRouter(prefix="/users/interests", tags=["User Interests"])


@router.post(
    "/{category_id}",
    status_code=status.HTTP_201_CREATED,
    response_model=CategoriesResponse,
)
def create_user_interest(
    category_id: UUID = Path(..., title="Category ID to add as interest"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return add_user_interest(db, user.id, category_id)


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user_interest(
    category_id: UUID = Path(..., title="Category ID to remove as interest"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    remove_user_interest(db, user.id, category_id)


@router.get("/me", response_model=Page[CategoriesResponse])
def list_my_interests(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    return paginate(list_user_interests(db, user.id))
