from pydantic import BaseModel
from app.schemas.common_enums import TargetType


class HabitTemplateResponse(BaseModel):
    id: str
    category_id: str
    creator_id: str
    name: str
    icon_id: str = None
    habit_type: str
    is_approved: bool
    unit_id: str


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
    habit_type: str
    is_approved: bool = False
    unit_id: str


class HabitProgress(BaseModel):
    template_id: str
    name: str
    value: int
    streak: int
    target_value: int
    unit_name: str
    unit_abbreviation: str
    min_value: int = 0
    target_type: TargetType = TargetType.DAILY