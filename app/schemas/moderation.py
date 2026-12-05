from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.moderation import ReportReason, ReportStatus, ReportTargetType

REPORT_DETAILS_MAX = 500


class ReportCreate(BaseModel):
    reason: ReportReason
    details: str | None = Field(None, max_length=REPORT_DETAILS_MAX)

    @field_validator("details")
    @classmethod
    def blank_to_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class BlockedUser(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    username: str
    name: str
    avatar_url: str | None = None
    blocked_at: datetime


class ReportOut(BaseModel):
    id: UUID
    target_type: ReportTargetType
    target_id: UUID
    reason: ReportReason
    details: str | None
    status: ReportStatus
    created_at: datetime
    resolved_at: datetime | None
    reporter_username: str | None
    target_username: str | None
    target_preview: str | None
    target_hidden: bool
    target_report_count: int


class ReportResolve(BaseModel):
    action: Literal["remove", "dismiss"]


class ReportResolveResult(BaseModel):
    resolved: int
    status: ReportStatus
