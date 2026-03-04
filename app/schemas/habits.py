from pydantic import BaseModel
from app.schemas.common_enums import TargetType, PublishingType
from datetime import date, datetime
from uuid import UUID
from app.models.habits.habit_templates import HabitType
from app.models.habits.habit_loggings import Status
from typing import Optional

class HabitTemplateResponse(BaseModel):
    id: UUID
    category_name: str
    name: str
    icon_url: str
    habit_type: str
    unit_name: str
    unit_abbreviation: str


class DetailedHabitTemplateResponse(HabitTemplateResponse):
    pass


class HabitTemplatePostRequest(BaseModel):
    category_id: str
    name: str
    icon_id: str = None
    habit_type: HabitType
    is_approved: bool = False
    unit_id: str


class HabitTemplatePostResponse(HabitTemplatePostRequest):
    category_id: UUID
    unit_id: UUID
    icon_id: UUID = None


class HabitProgress(BaseModel):
    template_id: UUID
    name: str
    value: int
    streak: int
    target_value: int
    unit_name: str
    unit_abbreviation: str
    min_value: int = 0
    target_type: TargetType = TargetType.DAILY


class TakeHabitRequest(BaseModel):
    template_id: UUID
    target_value: float
    target_type: TargetType
    publishing_type: PublishingType


class HabitLogBase(BaseModel):
    value: float
    date: date
    log_note: str


class HabitLogResponse(HabitLogBase):
    id: UUID
    template_id: UUID
    status: Status
    logged_at: datetime


class HabitLogPatchRequest(HabitLogBase):
    value: Optional[float]
    date: Optional[date]
    log_note: Optional[str]


class HabitLogPostRequest(HabitLogBase):
    template_id: UUID
