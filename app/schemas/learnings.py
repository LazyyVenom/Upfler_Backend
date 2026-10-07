from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.schemas.rewards import RewardSummary


class LearningBase(BaseModel):
    title: str
    takeaway: str
    category: str | None = None


class LearningCreate(LearningBase):
    pass


class LearningUpdate(BaseModel):
    title: str | None = None
    takeaway: str | None = None
    category: str | None = None


class LearningResponse(LearningBase):
    id: UUID
    user_id: UUID
    created_at: datetime
    updated_at: datetime
    rewards: RewardSummary | None = None

    model_config = ConfigDict(from_attributes=True)


class LearningListResponse(BaseModel):
    items: list[LearningResponse]
    total: int
