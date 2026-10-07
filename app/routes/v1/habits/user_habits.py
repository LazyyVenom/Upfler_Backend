from uuid import UUID

from fastapi import APIRouter, Depends, Path, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.models.users import User
from app.schemas.habits import HabitProgress, HabitUnitResponse, TakeHabitRequest
from app.services.habits import (
    list_habit_progress,
    list_units,
    remove_user_habit,
    take_template,
)

router = APIRouter(prefix="/habits", tags=["Habits"])


@router.get("/me", response_model=list[HabitProgress])
def get_my_habits(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    return list_habit_progress(db, user)


@router.get("/units", response_model=list[HabitUnitResponse])
def get_habit_units(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    return list_units(db)


@router.post("", status_code=status.HTTP_201_CREATED)
def take_habit_template(
    request: TakeHabitRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    take_template(db, user.id, request)
    return {"status": "ok"}


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_my_habit(
    template_id: UUID = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    remove_user_habit(db, user, template_id)
