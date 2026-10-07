import enum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    text,
)

from app.db.database import Base


class FocusKind(enum.StrEnum):
    TIMER = "TIMER"
    STOPWATCH = "STOPWATCH"


class FocusMode(enum.StrEnum):
    FOCUS = "FOCUS"
    SHORT_BREAK = "SHORT_BREAK"
    LONG_BREAK = "LONG_BREAK"


class FocusSession(Base):
    __tablename__ = "focus_sessions"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    template_id = Column(ForeignKey("habit_templates.id", ondelete="SET NULL"), nullable=True)
    kind = Column(String(16), nullable=False)
    mode = Column(String(16), nullable=False)
    planned_seconds = Column(Integer, nullable=True)
    duration_seconds = Column(Integer, nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=False)
    ended_at = Column(DateTime(timezone=True), nullable=False)
    completed = Column(Boolean, nullable=False, default=True)
    habit_log_id = Column(ForeignKey("habit_loggings.id", ondelete="SET NULL"), nullable=True)
    logged_value = Column(Float, nullable=True)
    client_session_id = Column(Uuid, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", "client_session_id", name="focus_client_session_uc"),
        Index("ix_focus_sessions_user_ended", "user_id", "ended_at"),
        CheckConstraint(
            "duration_seconds >= 0 AND duration_seconds <= 86400", name="focus_duration_range"
        ),
        CheckConstraint(
            "abs(logged_value) < 'Infinity'::float8", name="focus_logged_value_finite"
        ),
    )


class UserFocusSettings(Base):
    __tablename__ = "user_focus_settings"

    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    focus_minutes = Column(Integer, nullable=False, server_default="25", default=25)
    short_break_minutes = Column(Integer, nullable=False, server_default="5", default=5)
    long_break_minutes = Column(Integer, nullable=False, server_default="15", default=15)
    long_break_interval = Column(Integer, nullable=False, server_default="4", default=4)
    auto_log = Column(Boolean, nullable=False, server_default="true", default=True)
    default_template_id = Column(
        ForeignKey("habit_templates.id", ondelete="SET NULL"), nullable=True
    )
