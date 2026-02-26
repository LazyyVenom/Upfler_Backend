from fastapi import APIRouter, HTTPException, Depends, Path, status
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.models.users import User
from app.core.dependencies import get_current_user
from app.schemas.categories import CategoriesResponse
from app.models.categories import Category
from app.models.user_interests import UserInterest
from typing import List
from uuid import UUID

router = APIRouter(prefix="/categories", tags=["Categories/Interests"])


@router.get("", response_model=List[CategoriesResponse])
def get_created_templates(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    categories = db.query(Category).all()
    return categories


@router.put("/{category_id}/take", status_code=status.HTTP_204_NO_CONTENT)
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
        return

    new_user_interest = UserInterest(category_id=category_id, user_id=user.id)

    db.add(new_user_interest)
    db.commit()


@router.get("/me", response_model=List[CategoriesResponse])
def get_created_templates(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    categories = (
        db.query(Category)
        .join(UserInterest, UserInterest.category_id == Category.id)
        .filter(UserInterest.user_id == user.id)
        .all()
    )
    return categories
