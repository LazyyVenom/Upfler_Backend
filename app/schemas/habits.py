import enum
from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import PublishingType, TargetType
from app.models.habits.habit_loggings import Status
from app.models.habits.habit_templates import HabitType
from app.schemas.numbers import HabitAmount, HabitTarget
from app.schemas.rewards import RewardSummary


class HabitTemplateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    category_id: UUID | None = None
    category_name: str
    name: str
    icon_url: str | None = None
    habit_type: HabitType
    unit_id: UUID | None = None
    unit_name: str
    unit_abbreviation: str | None = None
    is_owner: bool = False


class HabitTemplatePostRequest(BaseModel):
    category_id: UUID
    name: str = Field(min_length=1, max_length=100)
    icon_id: UUID | None = None
    habit_type: HabitType = HabitType.POSITIVE
    unit_id: UUID


class HabitTemplatePatchRequest(BaseModel):
    category_id: UUID | None = None
    name: str | None = Field(default=None, min_length=1, max_length=100)
    icon_id: UUID | None = None
    habit_type: HabitType | None = None


class HabitTemplatePostResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    category_id: UUID
    name: str
    icon_id: UUID | None = None
    habit_type: HabitType
    is_approved: bool
    unit_id: UUID


class HabitProgress(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    template_id: UUID
    name: str
    value: float
    streak: int
    target_value: float
    unit_name: str | None = None
    unit_abbreviation: str | None = None
    min_value: float = 0
    target_type: TargetType = TargetType.DAILY
    publishing_type: PublishingType | None = None


class TakeHabitRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    template_id: UUID
    target_value: HabitTarget
    target_type: TargetType = TargetType.DAILY
    publishing_type: PublishingType = PublishingType.PUBLIC


class HabitLogBase(BaseModel):
    value: float = Field(ge=0)
    date: date
    log_note: str | None = Field(default=None, max_length=500)


class HabitLogResponse(HabitLogBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    template_id: UUID
    status: Status
    logged_at: datetime | None = None
    rewards: RewardSummary | None = None


class LogMode(enum.StrEnum):
    SET = "SET"
    INCREMENT = "INCREMENT"


class HabitLogPostRequest(HabitLogBase):
    model_config = ConfigDict(allow_inf_nan=False)

    template_id: UUID
    value: HabitAmount
    mode: LogMode = LogMode.SET
    client_request_id: UUID | None = None


class HabitUnitResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    abbreviation: str | None = None
    min_value: float
    max_value: float
    step_size: float | None = None


class HabitLogListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    template_id: UUID
    date: date
    value: float
    status: Status
    log_note: str | None = None
    logged_at: datetime | None = None
