from sqlalchemy.orm import Session
from sqlalchemy.orm.query import Query
from fastapi import HTTPException, status
from datetime import date
from uuid import UUID
from app.models.habits.habit_loggings import HabitLogging
from app.models.habits.user_habits import UserHabit
from app.schemas.common_enums import PublishingType


def check_habit_access(
    db: Session,
    user_id: UUID,
    template_id: UUID,
    mine: bool = False,
    is_friend: bool = False,
) -> UserHabit:
    """Validates access to a user's habit and returns the UserHabit row."""
    user_habit = (
        db.query(UserHabit)
        .filter(UserHabit.user_id == user_id, UserHabit.template_id == template_id)
        .first()
    )
    if not user_habit:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Habit not found for user")

    if mine:
        return user_habit

    if user_habit.publishing_type == PublishingType.PRIVATE:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This habit is private")

    if user_habit.publishing_type == PublishingType.FRIENDS and not is_friend:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This habit is friends-only")

    return user_habit


def get_user_habit_loggings(
    db: Session,
    user_id: UUID,
    template_id: UUID,
    start_date: date,
    end_date: date,
    mine: bool = False,
    is_friend: bool = False,
) -> Query[HabitLogging]:
    check_habit_access(db, user_id, template_id, mine=mine, is_friend=is_friend)

    return db.query(HabitLogging).filter(
        HabitLogging.user_id == user_id,
        HabitLogging.template_id == template_id,
        HabitLogging.date >= start_date,
        HabitLogging.date <= end_date,
    )
