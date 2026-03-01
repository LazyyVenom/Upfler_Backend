from fastapi import APIRouter, HTTPException, Depends, Path, status
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.models.users import User
from app.core.dependencies import get_current_user
from app.schemas.categories import CategoriesResponse
from app.models.categories import Category
from typing import List

router = APIRouter(prefix="/categories", tags=["Categories"])


@router.get("", response_model=List[CategoriesResponse])
def get_created_templates(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    categories = db.query(Category).all()
    return categories
