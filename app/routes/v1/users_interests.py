from fastapi import APIRouter, HTTPException, Depends, Path, status
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.models.users import User
from app.core.dependencies import get_current_user
from app.schemas.categories import CategoriesResponse
from app.models.categories import Category
from app.models.user_interests import UserInterest
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from uuid import UUID

router = APIRouter(prefix="/users/interests", tags=["User Interests"])


@router.post(
    "/{category_id}",
    status_code=status.HTTP_201_CREATED,
    response_model=CategoriesResponse,
)
def add_user_interest(
    category_id: UUID = Path(..., title="Category ID to add as interest"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    existing = (
        db.query(UserInterest)
        .filter(
            UserInterest.user_id == user.id,
            UserInterest.category_id == category_id,
        )
        .first()
    )

    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Interest Already Exists")

    new_user_interest = UserInterest(category_id=category_id, user_id=user.id)

    db.add(new_user_interest)
    db.commit()
    return db.query(Category).filter(Category.id == category_id).first()

@router.delete(
    "/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_user_interest(
    category_id: UUID = Path(..., title="Category ID to delete as interest"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    existing = (
        db.query(UserInterest)
        .filter(
            UserInterest.user_id == user.id,
            UserInterest.category_id == category_id,
        )
        .first()
    )

    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interest Not Found For The User")

    db.delete(existing)
    db.commit()


@router.get("/me", response_model=Page[CategoriesResponse])
def get_created_templates(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    categories = (
        db.query(Category)
        .join(UserInterest, UserInterest.category_id == Category.id)
        .filter(UserInterest.user_id == user.id)
    )
    return paginate(categories)
