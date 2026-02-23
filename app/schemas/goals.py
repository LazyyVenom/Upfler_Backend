from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from app.schemas.common_enums import PublishingType


class GoalBase(BaseModel):
    title: str
    description: Optional[str] = None
    quote: Optional[str] = None
    publishing_type: PublishingType


class GoalCreationRequest(GoalBase):
    pass


class GoalResponse(GoalBase):
    id: str
    created_at: datetime
