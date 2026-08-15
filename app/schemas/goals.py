import uuid
from datetime import datetime

from pydantic import BaseModel

from app.schemas.common_enums import PublishingType


class GoalBase(BaseModel):
    title: str
    description: str | None = None
    quote: str | None = None
    publishing_type: PublishingType


class GoalShortResponse(BaseModel):
    id: uuid.UUID
    title: str


class GoalCreationRequest(GoalBase):
    pass


class GoalResponse(GoalBase):
    id: uuid.UUID
    created_at: datetime
