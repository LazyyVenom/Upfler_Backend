from pydantic import BaseModel
from datetime import datetime, timedelta
from app.schemas.common_enums import PublishingType


class TaskBase(BaseModel):
    title: str
    completed: bool = False
    publishing_type: PublishingType
    end_time: datetime


class TaskResponse(TaskBase):
    id: str
    created_at: datetime


class TaskCreationRequest(TaskBase):
    pass
