from datetime import UTC, date, datetime, timedelta
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.focus import FocusKind, FocusMode
from app.schemas.rewards import RewardSummary

CLOCK_SKEW = timedelta(seconds=60)
MAX_SESSION_AGE = timedelta(hours=48)


class FocusSessionCreate(BaseModel):
    kind: FocusKind
    mode: FocusMode = FocusMode.FOCUS
    template_id: UUID | None = None
    planned_seconds: int | None = Field(default=None, ge=0, le=86400)
    duration_seconds: int = Field(gt=0, le=86400)
    started_at: datetime
    ended_at: datetime
    completed: bool = True
    log_to_habit: bool = True
    client_session_id: UUID

    @model_validator(mode="after")
    def check_times(self) -> Self:
        self.started_at = _aware(self.started_at)
        self.ended_at = _aware(self.ended_at)
        if self.ended_at <= self.started_at:
            raise ValueError("ended_at must be after started_at")
        now = datetime.now(UTC)
        if self.ended_at > now + CLOCK_SKEW:
            raise ValueError("ended_at cannot be in the future")
        if self.ended_at < now - MAX_SESSION_AGE:
            raise ValueError("ended_at is too far in the past")
        span = self.ended_at - self.started_at + CLOCK_SKEW
        if self.duration_seconds > span.total_seconds():
            raise ValueError("duration_seconds exceeds the session interval")
        return self


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


class FocusSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    kind: FocusKind
    mode: FocusMode
    template_id: UUID | None = None
    planned_seconds: int | None = None
    duration_seconds: int
    started_at: datetime
    ended_at: datetime
    completed: bool
    habit_log_id: UUID | None = None
    logged_value: float | None = None
    client_session_id: UUID
    rewards: RewardSummary | None = None


class FocusDayStat(BaseModel):
    date: date
    seconds: int
    sessions: int


class FocusHabitStat(BaseModel):
    template_id: UUID | None = None
    seconds: int


class FocusStatsResponse(BaseModel):
    total_seconds: int
    sessions_count: int
    by_day: list[FocusDayStat]
    by_habit: list[FocusHabitStat]


class FocusSettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    focus_minutes: int
    short_break_minutes: int
    long_break_minutes: int
    long_break_interval: int
    auto_log: bool
    default_template_id: UUID | None = None


class FocusSettingsUpdate(BaseModel):
    focus_minutes: int = Field(ge=1, le=180)
    short_break_minutes: int = Field(ge=1, le=60)
    long_break_minutes: int = Field(ge=1, le=60)
    long_break_interval: int = Field(ge=2, le=12)
    auto_log: bool
    default_template_id: UUID | None = None
