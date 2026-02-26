from fastapi import APIRouter, Depends, Path
from sqlalchemy.orm import Session
from app.models.users import User
from app.db.database import get_db
from app.core.dependencies import get_current_user
from app.schemas.habits import (
    HabitTemplateResponse,
    HabitTemplatePostResponse,
    HabitTemplatePostRequest,
    DetailedHabitTemplateResponse,
)
from typing import Optional
from uuid import UUID
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from app.models.habits.habit_templates import HabitTemplate
from app.models.units import Unit
from app.models.icons import Icon
from app.models.categories import Category

router = APIRouter(prefix="/habits/templates", tags=["Habit Templates"])


@router.get("", response_model=Page[HabitTemplateResponse])
def get_habit_templates(
    category_id: Optional[str] = None,
    search_query: Optional[str] = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = db.query(
        HabitTemplate.id,
        Category.name.label("category_name"),
        HabitTemplate.name,
        Icon.url.label("icon_url"),
        HabitTemplate.habit_type,
        Unit.name.label("unit_name"),
        Unit.abbreviation.label("unit_abbreviation"),
    )
    if category_id:
        query = query.filter(HabitTemplate.category_id == category_id)
    if search_query:
        print(search_query)
        query = query.filter(HabitTemplate.name.ilike(f"{search_query}%"))

    query = query.join(Category, HabitTemplate.category_id == Category.id)
    query = query.join(Icon, HabitTemplate.icon_id == Icon.id)
    query = query.join(Unit, HabitTemplate.unit_id == Unit.id)
    return paginate(query)


@router.post("", response_model=HabitTemplatePostResponse)
def create_habit_templates(
    request: HabitTemplatePostRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    new_template = HabitTemplate(
        category_id=request.category_id,
        creator_id=user.id,
        name=request.name,
        icon_id=request.icon_id,
        habit_type=request.habit_type,
        unit_id=request.unit_id,
    )
    db.add(new_template)
    db.commit()
    db.refresh(new_template)
    return new_template


@router.get("/me", response_model=Page[HabitTemplateResponse])
def get_created_templates(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    templates = (
        db.query(
            HabitTemplate.id,
            Category.name.label("category_name"),
            HabitTemplate.name,
            Icon.url.label("icon_url"),
            HabitTemplate.habit_type,
            Unit.name.label("unit_name"),
            Unit.abbreviation.label("unit_abbreviation"),
        )
        .filter(HabitTemplate.creator_id == user.id)
        .join(Category, HabitTemplate.category_id == Category.id)
        .join(Icon, HabitTemplate.icon_id == Icon.id)
        .join(Unit, HabitTemplate.unit_id == Unit.id)
    )
    return paginate(templates)


@router.get("/{template_id}", response_model=DetailedHabitTemplateResponse)
def get_detailed_template_info(
    template_id: UUID = Path(..., description="ID of the habit template"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = db.query(
        HabitTemplate.id,
        Category.name.label("category_name"),
        HabitTemplate.name,
        Icon.url.label("icon_url"),
        HabitTemplate.habit_type,
        Unit.name.label("unit_name"),
        Unit.abbreviation.label("unit_abbreviation"),
    )
    query = query.filter(HabitTemplate.id == template_id)
    query = query.join(Category, HabitTemplate.category_id == Category.id)
    query = query.join(Icon, HabitTemplate.icon_id == Icon.id)
    query = query.join(Unit, HabitTemplate.unit_id == Unit.id)

    return query.first()
