import math
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field


def _mark_non_finite(value):
    if isinstance(value, float) and not math.isfinite(value):
        return "non-finite"
    return value


FiniteFloat = Annotated[float, BeforeValidator(_mark_non_finite)]


class TrackerCreate(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    title: str = Field(min_length=1, max_length=120)
    target_value: FiniteFloat = Field(gt=0)
    unit_label: str | None = Field(default=None, max_length=16)
    unit_position: Literal["prefix", "suffix"] = "suffix"
    step: FiniteFloat = Field(default=1, gt=0)
    color_theme: str | None = Field(default=None, max_length=24)


class TrackerUpdate(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    title: str | None = Field(default=None, min_length=1, max_length=120)
    target_value: FiniteFloat | None = Field(default=None, gt=0)
    unit_label: str | None = Field(default=None, max_length=16)
    unit_position: Literal["prefix", "suffix"] | None = None
    step: FiniteFloat | None = Field(default=None, gt=0)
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
    model_config = ConfigDict(allow_inf_nan=False)

    amount: FiniteFloat
    note: str | None = None


class SetValueRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    value: FiniteFloat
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
