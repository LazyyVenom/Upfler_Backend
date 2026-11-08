from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import PublishingType
from app.schemas.rewards import RewardSummary
from app.schemas.social.author import AuthorInfo


class LearningBase(BaseModel):
    title: str
    takeaway: str
    category: str | None = None
    publishing_type: PublishingType = PublishingType.PRIVATE


class LearningCreate(LearningBase):
    title: str = Field(min_length=1, max_length=200)
    takeaway: str = Field(min_length=1, max_length=5000)
    category: str | None = Field(default=None, max_length=100)
    publishing_type: PublishingType = PublishingType.PRIVATE


class LearningUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    takeaway: str | None = Field(default=None, min_length=1, max_length=5000)
    category: str | None = Field(default=None, max_length=100)
    publishing_type: PublishingType | None = None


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


class LearningDetailResponse(LearningBase):
    id: UUID
    created_at: datetime
    updated_at: datetime
    author: AuthorInfo
    is_owner: bool
