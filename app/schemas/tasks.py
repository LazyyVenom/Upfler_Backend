import uuid
from datetime import datetime

from pydantic import BaseModel

from app.schemas.common_enums import PublishingType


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


class TaskCreationRequest(TaskBase):
    pass


class CompleteTaskRequest(BaseModel):
    completed: bool
