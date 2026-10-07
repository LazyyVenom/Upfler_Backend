import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common_enums import PublishingType


class GoalBase(BaseModel):
    title: str
    description: str | None = None
    quote: str | None = None
    publishing_type: PublishingType


class GoalCreationRequest(GoalBase):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    quote: str | None = Field(default=None, max_length=500)


class GoalUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    quote: str | None = Field(default=None, max_length=500)
    publishing_type: PublishingType | None = None


class GoalShortResponse(BaseModel):
    id: uuid.UUID
    title: str


class GoalResponse(GoalBase):
    id: uuid.UUID
    created_at: datetime
