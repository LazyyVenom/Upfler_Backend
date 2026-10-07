from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.schemas.common_enums import TargetType

DayStatus = Literal["COMPLETE", "INCOMPLETE", "SKIPPED"]


class DayStat(BaseModel):
    value: float
    status: DayStatus


class HabitStatsResponse(BaseModel):
    habit_id: UUID
    start_date: date
    end_date: date
    data: dict[date, float]
    days: dict[date, DayStat]
    total_count: int
    streak: int
    longest_streak: int
    completion_rate: float
    target_value: float
    target_type: TargetType
    unit_abbreviation: str | None = None


class OverviewDay(BaseModel):
    date: date
    value: float
    status: DayStatus


class OverviewHabit(BaseModel):
    template_id: UUID
    name: str
    unit_abbreviation: str | None = None
    target_value: float
    target_type: TargetType
    streak: int
    longest_streak: int
    days: list[OverviewDay]


class OverviewDailySummary(BaseModel):
    date: date
    completed_count: int
    total_habits: int
    percentage: int


class OverviewToday(BaseModel):
    completed: int
    total: int
    rate: float


class HabitOverviewResponse(BaseModel):
    start_date: date
    end_date: date
    habits: list[OverviewHabit]
    daily_summary: list[OverviewDailySummary]
    today: OverviewToday
