import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common_enums import PublishingType
from app.schemas.rewards import RewardSummary

TITLE_MAX_LENGTH = 200


class TaskBase(BaseModel):
    title: str = Field(min_length=1, max_length=TITLE_MAX_LENGTH)
    completed: bool = False
    publishing_type: PublishingType = PublishingType.PRIVATE
    end_time: datetime | None = None


class TaskShortResponse(BaseModel):
    title: str
    completed: bool = False
    end_time: datetime | None = None


class TaskResponse(TaskBase):
    title: str
    id: uuid.UUID
    created_at: datetime
    completed_at: datetime | None = None
    rewards: RewardSummary | None = None


class TaskCreationRequest(TaskBase):
    pass


class TaskUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=TITLE_MAX_LENGTH)
    end_time: datetime | None = None
    publishing_type: PublishingType | None = None
    completed: bool | None = None


class TaskStatsResponse(BaseModel):
    completed_total: int
    open_total: int
