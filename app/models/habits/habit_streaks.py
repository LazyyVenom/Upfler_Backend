from sqlalchemy import Column, ForeignKey, Integer, Date
from app.db.database import Base

class HabitStreaks(Base):
    __tablename__ = "habit_streaks"

    template_id = Column(ForeignKey("habit_templates.id"), primary_key=True, index=True)
    user_id = Column(ForeignKey("users.id"), primary_key=True, index=True)
    current_streak_count = Column(Integer, server_default=0, nullable=False)
    longest_streak_count = Column(Integer, server_default=0, nullable=False)
    current_streak_start_date = Column(Date)
    last_logged_date = Column(Date, server_default="CURRENT_DATE")