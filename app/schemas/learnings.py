from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.rewards import RewardSummary


class LearningBase(BaseModel):
    title: str
    takeaway: str
    category: str | None = None


class LearningCreate(LearningBase):
    title: str = Field(min_length=1, max_length=200)
    takeaway: str = Field(min_length=1, max_length=5000)
    category: str | None = Field(default=None, max_length=100)


class LearningUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    takeaway: str | None = Field(default=None, min_length=1, max_length=5000)
    category: str | None = Field(default=None, max_length=100)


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
