from sqlalchemy.orm import Session
from sqlalchemy.orm.query import RowReturningQuery
from app.models.habits.habit_templates import HabitTemplate
from app.models.habits.habit_loggings import HabitLogging
from app.models.habits.user_habits import UserHabit
from app.models.units import Unit
from app.schemas.habits import HabitProgress
from uuid import UUID
from app.models.units import Unit
from app.models.icons import Icon
from app.models.categories import Category
from typing import List


def get_user_habit_progress(
    db: Session, user_id: UUID, mine: bool = False, for_friends: bool = False
) -> List[HabitProgress]:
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


def get_user_habit_templates(db: Session, user_id: UUID) -> RowReturningQuery:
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
        .filter(HabitTemplate.creator_id == user_id)
        .join(Category, HabitTemplate.category_id == Category.id)
        .join(Icon, HabitTemplate.icon_id == Icon.id)
        .join(Unit, HabitTemplate.unit_id == Unit.id)
    )
    return templates
