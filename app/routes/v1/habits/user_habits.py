from fastapi import APIRouter, Depends, status, HTTPException
from typing import List
from sqlalchemy.orm import Session
from app.models.users import User
from app.db.database import get_db
from app.core.dependencies import get_current_user
from app.schemas.habits import HabitProgress, TakeHabitRequest
from app.models.habits.user_habits import UserHabit
from app.utils.habits_progress_utils import get_user_habit_progress

router = APIRouter(prefix="/habits", tags=["Habits"])


@router.get("/me", response_model=List[HabitProgress])
def get_habit_templates(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    progress_items = get_user_habit_progress(db, user.id)

    return progress_items


@router.post("", status_code=status.HTTP_201_CREATED)
def take_habit_template(
    request: TakeHabitRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not request:
        raise HTTPException(400)

    user_habit = (
        db.query(UserHabit)
        .filter(
            UserHabit.user_id == user.id, UserHabit.template_id == request.template_id
        )
        .first()
    )
    if not user_habit:
        user_habit = UserHabit(
            user_id=user.id,
            template_id=request.template_id,
            publishing_type=request.publishing_type,
            target_value=request.target_value,
            target_type=request.target_type,
        )
        db.add(user_habit)
        db.commit()

    return
