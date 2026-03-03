from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from app.schemas.common_enums import PublishingType
import uuid


class GoalBase(BaseModel):
    title: str
    description: Optional[str] = None
    quote: Optional[str] = None
    publishing_type: PublishingType


class GoalShortResponse(BaseModel):
    id: uuid.UUID
    title: str


class GoalCreationRequest(GoalBase):
    pass


class GoalResponse(GoalBase):
    id: uuid.UUID
    created_at: datetime
