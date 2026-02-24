from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.models.users import User
from app.db.database import get_db
from app.core.dependencies import get_current_user
from app.schemas.habits import (
    HabitTemplateResponse,
    HabitTemplatePostRequest,
)
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from app.models.habits.habit_templates import HabitTemplate

router = APIRouter(prefix="/habits/templates", tags=["Habit Templates"])


@router.get("", response_model=Page[HabitTemplateResponse])
def get_habit_templates(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    templates = db.query(HabitTemplate)
    return paginate(templates)


@router.post("", response_model=HabitTemplateResponse)
def get_habit_templates(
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
        is_approved=request.is_approved if hasattr(request, "is_approved") else False,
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
    templates = db.query(HabitTemplate).filter(HabitTemplate.creator_id == user.id)
    return paginate(templates)
