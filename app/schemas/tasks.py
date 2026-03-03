from pydantic import BaseModel
from datetime import datetime, timedelta
from app.schemas.common_enums import PublishingType
from typing import Optional
import uuid


class TaskBase(BaseModel):
    title: str
    completed: Optional[bool] = False
    publishing_type: PublishingType = PublishingType.PRIVATE
    end_time: Optional[datetime] = None


class TaskShortResponse(BaseModel):
    title: str
    completed: Optional[bool] = False
    end_time: Optional[datetime] = None


class TaskResponse(TaskBase):
    id: uuid.UUID
    created_at: datetime


class TaskCreationRequest(TaskBase):
    pass


class CompleteTaskRequest(BaseModel):
    completed: bool
