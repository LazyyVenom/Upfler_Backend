from pydantic import BaseModel
from app.schemas.common_enums import TargetType, PublishingType
from uuid import UUID
from app.models.habits.habit_templates import HabitType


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

class HabitLogPostRequest(BaseModel):
    pass


class HabitLogGetRequest(BaseModel):
    pass


class HabitLogPatchRequest(BaseModel):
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