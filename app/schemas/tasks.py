from pydantic import BaseModel
from datetime import datetime, timedelta
from app.schemas.common_enums import PublishingType
import uuid


class TaskBase(BaseModel):
    title: str
    completed: bool = False
    publishing_type: PublishingType = PublishingType.PRIVATE
    end_time: datetime


class TaskShortResponse(BaseModel):
    title: str
    completed: bool = False
    end_time: datetime


class TaskResponse(TaskBase):
    id: uuid.UUID
    created_at: datetime


class TaskCreationRequest(TaskBase):
    pass


class CompleteTaskRequest(BaseModel):
    completed: bool
