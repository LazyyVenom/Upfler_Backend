from pydantic import BaseModel
from uuid import UUID
from typing import Dict
from datetime import date

class HabitStatsResponse(BaseModel):
    habit_id: UUID
    name: str
    start_date: date
    end_date: date
    data: Dict[date, int] 
    total_count: int
    streak: int