from fastapi import APIRouter, Depends
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.models.users import User
from app.schemas.categories import CategoriesResponse
from app.services.categories import list_categories

router = APIRouter(prefix="/categories", tags=["Categories"])


@router.get("", response_model=Page[CategoriesResponse])
def get_categories(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    return paginate(list_categories(db))
