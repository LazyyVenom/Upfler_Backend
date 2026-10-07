from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class NotificationActor(BaseModel):
    username: str
    name: str
    avatar_url: str | None = None


class NotificationResponse(BaseModel):
    id: UUID
    type: str
    category: str
    entity_id: str | None = None
    payload: dict | None = None
    read: bool
    created_at: datetime
    actor: NotificationActor | None = None


class UnreadCountResponse(BaseModel):
    count: int


class NotificationReadUpdate(BaseModel):
    read: bool


class NotificationPreferencesResponse(BaseModel):
    social_alerts: bool
    streak_reminders: bool


class NotificationPreferencesUpdate(BaseModel):
    social_alerts: bool | None = None
    streak_reminders: bool | None = None
