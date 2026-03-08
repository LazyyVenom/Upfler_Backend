from sqlalchemy.orm import Session
from sqlalchemy.orm.query import RowReturningQuery
from sqlalchemy import func, case, and_
from app.models.habits.habit_templates import HabitTemplate
from app.models.habits.habit_loggings import HabitLogging
from app.models.habits.user_habits import UserHabit
from app.models.units import Unit
from app.schemas.common_enums import TargetType
from uuid import UUID
from app.models.icons import Icon
from app.models.categories import Category
from typing import List
from datetime import date, timedelta


def get_user_habit_progress(db: Session, user_id: UUID) -> RowReturningQuery:
    today = date.today()
    week_ago = today - timedelta(days=6)
    month_ago = today - timedelta(days=29)

    value_expr = func.coalesce(
        func.sum(
            case(
                (
                    and_(
                        UserHabit.target_type == TargetType.DAILY,
                        HabitLogging.date == today,
                    ),
                    HabitLogging.value,
                ),
                (
                    and_(
                        UserHabit.target_type == TargetType.WEEKLY,
                        HabitLogging.date >= week_ago,
                    ),
                    HabitLogging.value,
                ),
                (
                    UserHabit.target_type == TargetType.MONTHLY,
                    HabitLogging.value,
                ),
                else_=None,
            )
        ),
        0,
    ).label("value")

    query = (
        db.query(
            HabitTemplate.id.label("template_id"),
            HabitTemplate.name.label("name"),
            value_expr,
            func.coalesce(UserHabit.current_streak_count, 0).label("streak"),
            func.coalesce(UserHabit.target_value, 0).label("target_value"),
            Unit.name.label("unit_name"),
            Unit.abbreviation.label("unit_abbreviation"),
            func.coalesce(Unit.min_value, 0).label("min_value"),
            UserHabit.target_type.label("target_type"),
            UserHabit.publishing_type.label("publishing_type"),
        )
        .join(HabitTemplate, UserHabit.template_id == HabitTemplate.id)
        .outerjoin(
            HabitLogging,
            and_(
                HabitLogging.template_id == UserHabit.template_id,
                HabitLogging.user_id == UserHabit.user_id,
                HabitLogging.date >= month_ago,
            ),
        )
        .outerjoin(Unit, HabitTemplate.unit_id == Unit.id)
        .filter(UserHabit.user_id == user_id)
        .group_by(
            HabitTemplate.id,
            HabitTemplate.name,
            UserHabit.current_streak_count,
            UserHabit.target_value,
            Unit.name,
            Unit.abbreviation,
            Unit.min_value,
            UserHabit.target_type,
            UserHabit.publishing_type,
        )
    )
    return query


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
