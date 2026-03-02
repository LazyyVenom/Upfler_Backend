from sqlalchemy.orm import Session
from app.models.habits.habit_templates import HabitTemplate
from app.models.habits.habit_loggings import HabitLogging
from app.models.habits.user_habits import UserHabit
from app.models.units import Unit
from uuid import UUID


def get_user_habit_progress(db: Session, user_id: UUID) -> list:
    habits_for_user = (
        db.query(UserHabit, HabitTemplate, HabitLogging, Unit)
        .join(HabitTemplate, UserHabit.template_id == HabitTemplate.id)
        .outerjoin(
            HabitLogging,
            (HabitLogging.template_id == UserHabit.template_id)
            & (HabitLogging.user_id == UserHabit.user_id),
        )
        .outerjoin(Unit, HabitTemplate.unit_id == Unit.id)
        .filter(UserHabit.user_id == user_id)
        .all()
    )

    progress_items = []
    for row in habits_for_user:
        user_habit = row[0]
        template = row[1]
        logging = row[2]
        unit = row[3]
        progress_items.append(
            {
                "template_id": template.id if template else None,
                "name": template.name if template else None,
                "value": logging.value if logging else 70,
                "streak": user_habit.current_streak_count if user_habit else 0,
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
