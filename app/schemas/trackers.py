from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class TrackerCreate(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    target_value: float = Field(gt=0)
    unit_label: str | None = Field(default=None, max_length=16)
    unit_position: Literal["prefix", "suffix"] = "suffix"
    step: float = Field(default=1, gt=0)
    color_theme: str | None = Field(default=None, max_length=24)


class TrackerUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    target_value: float | None = Field(default=None, gt=0)
    unit_label: str | None = Field(default=None, max_length=16)
    unit_position: Literal["prefix", "suffix"] | None = None
    step: float | None = Field(default=None, gt=0)
    color_theme: str | None = Field(default=None, max_length=24)


class TrackerResponse(BaseModel):
    id: UUID
    title: str
    current_value: float
    target_value: float
    unit_label: str | None
    unit_position: str
    step: float
    color_theme: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class EntryCreate(BaseModel):
    amount: float
    note: str | None = None


class SetValueRequest(BaseModel):
    value: float
    note: str | None = None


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
