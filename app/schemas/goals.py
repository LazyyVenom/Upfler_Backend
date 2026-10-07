import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import PublishingType


class GoalCreationRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    quote: str | None = Field(default=None, max_length=500)
    publishing_type: PublishingType


class GoalUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    quote: str | None = Field(default=None, max_length=500)
    publishing_type: PublishingType | None = None


class GoalShortResponse(BaseModel):
    id: uuid.UUID
    title: str


class GoalResponse(BaseModel):
    id: uuid.UUID
    title: str
    description: str | None = None
    quote: str | None = None
    publishing_type: PublishingType
    created_at: datetime
