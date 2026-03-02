from fastapi import APIRouter, HTTPException, Depends, Path, status
from sqlalchemy.orm import Session
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from app.db.database import get_db
from app.models.users import User
from app.core.dependencies import get_current_user
from app.schemas.categories import CategoriesResponse
from app.models.categories import Category
from app.models.icons import Icon

router = APIRouter(prefix="/categories", tags=["Categories"])


@router.get("", response_model=Page[CategoriesResponse])
def get_created_templates(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    query = db.query(
        Category.id, Category.name, Category.description, Icon.url.label("icon_url")
    ).join(Icon, Category.icon_id == Icon.id)

    return paginate(query)
