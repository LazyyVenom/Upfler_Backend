from datetime import date
from uuid import UUID

from pydantic import BaseModel


class HabitStatsResponse(BaseModel):
    habit_id: UUID
    start_date: date
    end_date: date
    data: dict[date, float]
    total_count: int
    streak: int
