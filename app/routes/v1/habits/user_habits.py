from uuid import UUID
from fastapi import APIRouter, Depends, Path, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.models.users import User
from app.schemas.habits import HabitProgress, TakeHabitRequest
from app.services.habits import (
    get_user_habit_progress,
    remove_user_habit,
    take_template,
)

router = APIRouter(prefix="/habits", tags=["Habits"])


@router.get("/me", response_model=list[HabitProgress])
def get_my_habits(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    return get_user_habit_progress(db, user.id).all()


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
    remove_user_habit(db, user.id, template_id)
