import uuid
from datetime import datetime

from pydantic import BaseModel

from app.schemas.common_enums import PublishingType
from app.schemas.rewards import RewardSummary


class TaskBase(BaseModel):
    title: str
    completed: bool | None = False
    publishing_type: PublishingType = PublishingType.PRIVATE
    end_time: datetime | None = None


class TaskShortResponse(BaseModel):
    title: str
    completed: bool | None = False
    end_time: datetime | None = None


class TaskResponse(TaskBase):
    id: uuid.UUID
    created_at: datetime
    completed_at: datetime | None = None
    rewards: RewardSummary | None = None


class TaskCreationRequest(TaskBase):
    pass


class TaskUpdateRequest(BaseModel):
    title: str | None = None
    end_time: datetime | None = None
    publishing_type: PublishingType | None = None
    completed: bool | None = None
