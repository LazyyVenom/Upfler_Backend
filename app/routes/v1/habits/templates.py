from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, status
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, get_optional_current_user
from app.core.rate_limit import HABIT_TEMPLATES, limit_user
from app.db.database import get_db
from app.models.users import User
from app.schemas.habits import (
    HabitTemplatePatchRequest,
    HabitTemplatePostRequest,
    HabitTemplatePostResponse,
    HabitTemplateResponse,
)
from app.services.habits import (
    create_template,
    delete_template,
    get_template_or_404,
    get_user_habit_templates,
    search_templates,
    update_template,
)

router = APIRouter(prefix="/habits/templates", tags=["Habit Templates"])


@router.get("", response_model=Page[HabitTemplateResponse])
def list_habit_templates(
    category_id: UUID | None = Query(None),
    search_query: str | None = Query(None, min_length=1, max_length=100),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_current_user),
):
    return paginate(search_templates(db, user.id if user else None, category_id, search_query))


@router.post(
    "",
    response_model=HabitTemplatePostResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[limit_user(HABIT_TEMPLATES)],
)
def create_habit_template(
    request: HabitTemplatePostRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return create_template(db, user.id, request)


@router.get("/me", response_model=Page[HabitTemplateResponse])
def list_my_habit_templates(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return paginate(get_user_habit_templates(db, user.id, viewer_id=user.id))


@router.get("/{template_id}", response_model=HabitTemplateResponse)
def get_habit_template(
    template_id: UUID = Path(..., description="ID of the habit template"),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_current_user),
):
    return get_template_or_404(db, template_id, user.id if user else None)


@router.patch("/{template_id}", response_model=HabitTemplateResponse)
def update_habit_template(
    request: HabitTemplatePatchRequest,
    template_id: UUID = Path(..., description="ID of the habit template"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return update_template(db, user, template_id, request)


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_habit_template(
    template_id: UUID = Path(..., description="ID of the habit template"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    delete_template(db, user, template_id)
