from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import PublishingType
from app.schemas.rewards import RewardSummary
from app.schemas.social.author import AuthorInfo


def _strip(value):
    return value.strip() if isinstance(value, str) else value


def _blank_to_none(value):
    value = _strip(value)
    return value or None


class LearningBase(BaseModel):
    title: str
    takeaway: str | None = None
    category: str | None = None
    publishing_type: PublishingType = PublishingType.PRIVATE


class LearningCreate(LearningBase):
    title: str = Field(min_length=1, max_length=200)
    takeaway: str | None = Field(default=None, max_length=5000)
    category: str | None = Field(default=None, max_length=100)
    publishing_type: PublishingType = PublishingType.PRIVATE

    _title = field_validator("title", mode="before")(_strip)
    _optional = field_validator("takeaway", "category", mode="before")(_blank_to_none)


class LearningUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    takeaway: str | None = Field(default=None, max_length=5000)
    category: str | None = Field(default=None, max_length=100)
    publishing_type: PublishingType | None = None

    _title = field_validator("title", mode="before")(_strip)
    _optional = field_validator("takeaway", "category", mode="before")(_blank_to_none)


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


class LearningCategoriesResponse(BaseModel):
    items: list[str]


class LearningDetailResponse(LearningBase):
    id: UUID
    created_at: datetime
    updated_at: datetime
    author: AuthorInfo
    is_owner: bool
