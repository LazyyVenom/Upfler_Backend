from fastapi import APIRouter, Depends, Path, status, HTTPException
from typing import List
from sqlalchemy.orm import Session
from app.models.users import User
from app.db.database import get_db
from app.core.dependencies import get_current_user
from app.schemas.habits import HabitProgress, TakeHabitRequest
from app.models.habits.habit_templates import HabitTemplate
from app.models.habits.habit_loggings import HabitLogging
from app.models.habits.habit_streaks import HabitStreak
from app.models.habits.user_habits import UserHabit
from app.models.units import Unit

router = APIRouter(prefix="/habits/users", tags=["Habits"])


@router.get("/me", response_model=List[HabitProgress])
def get_habit_templates(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):

    habits_for_user = (
        db.query(UserHabit, HabitTemplate, HabitLogging, HabitStreak, Unit)
        .join(HabitTemplate, UserHabit.template_id == HabitTemplate.id)
        .outerjoin(
            HabitLogging,
            (HabitLogging.template_id == UserHabit.template_id)
            & (HabitLogging.user_id == UserHabit.user_id),
        )
        .outerjoin(
            HabitStreak,
            (HabitStreak.template_id == UserHabit.template_id)
            & (HabitStreak.user_id == UserHabit.user_id),
        )
        .outerjoin(Unit, HabitTemplate.unit_id == Unit.id)
        .filter(UserHabit.user_id == user.id)
        .all()
    )

    progress_items = []
    for row in habits_for_user:
        user_habit = row[0]
        template = row[1]
        logging = row[2]
        streak = row[3]
        unit = row[4]
        progress_items.append(
            {
                "template_id": template.id if template else None,
                "name": template.name if template else None,
                "value": logging.value if logging else 0,
                "streak": streak.streak_count if streak else 0,
                "target_value": (
                    getattr(user_habit, "target_value", 0) if user_habit else 0
                ),
                "unit_name": unit.name if unit else None,
                "unit_abbreviation": unit.abbreviation if unit else None,
                "min_value": unit.min_value if unit else 0,
                "target_type": user_habit.target_type,
            }
        )

    return progress_items


@router.patch("/{template_id}/take", status_code=status.HTTP_204_NO_CONTENT)
def take_habit_template(
    template_id: str = Path(..., description="ID of the habit template to take"),
    request: TakeHabitRequest = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not request:
        return HTTPException(400)

    user_habit = (
        db.query(UserHabit)
        .filter(UserHabit.user_id == user.id, UserHabit.template_id == template_id)
        .first()
    )
    if not user_habit:
        user_habit = UserHabit(
            user_id=user.id,
            template_id=template_id,
            publishing_type=request.publishing_type,
            target_value=request.target_value,
            target_type=request.target_type,
        )
        db.add(user_habit)
        db.commit()
        db.refresh(user_habit)

    return
