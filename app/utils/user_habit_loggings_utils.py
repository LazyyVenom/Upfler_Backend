from uuid import UUID
from app.models.habits.habit_loggings import HabitLogging
from app.models.habits.user_habits import UserHabit
from sqlalchemy.orm import Session


def get_user_habit_loggings(db: Session, user_id: UUID, habit_id: UUID):
    pass
