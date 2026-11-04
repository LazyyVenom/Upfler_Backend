from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import PublishingType
from app.schemas.numbers import TrackerAmount, TrackerPositive


class TrackerCreate(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    title: str = Field(min_length=1, max_length=120)
    target_value: TrackerPositive
    unit_label: str | None = Field(default=None, max_length=16)
    unit_position: Literal["prefix", "suffix"] = "suffix"
    step: TrackerPositive = 1
    color_theme: str | None = Field(default=None, max_length=24)
    publishing_type: PublishingType = PublishingType.PRIVATE


class TrackerUpdate(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    title: str | None = Field(default=None, min_length=1, max_length=120)
    target_value: TrackerPositive | None = None
    unit_label: str | None = Field(default=None, max_length=16)
    unit_position: Literal["prefix", "suffix"] | None = None
    step: TrackerPositive | None = None
    color_theme: str | None = Field(default=None, max_length=24)
    publishing_type: PublishingType | None = None


class TrackerResponse(BaseModel):
    id: UUID
    title: str
    current_value: float
    target_value: float
    unit_label: str | None
    unit_position: str
    step: float
    color_theme: str | None
    publishing_type: PublishingType
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class EntryCreate(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    amount: TrackerAmount
    note: str | None = Field(default=None, max_length=500)


class SetValueRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    value: TrackerAmount
    note: str | None = Field(default=None, max_length=500)


class EntryResponse(BaseModel):
    id: UUID
    amount: float
    note: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class UnitCreate(BaseModel):
    label: str = Field(min_length=1, max_length=40)
    value: str = Field(min_length=1, max_length=16)
    position: Literal["prefix", "suffix"] = "suffix"
    category: str = Field(default="custom", max_length=32)


class UnitResponse(BaseModel):
    id: UUID
    label: str
    value: str
    position: str
    category: str
    is_system: bool

    model_config = ConfigDict(from_attributes=True)
