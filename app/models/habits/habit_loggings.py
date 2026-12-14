import enum

from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)

from app.db.database import Base


class Status(enum.Enum):
    COMPLETE = "COMPLETE"
    INCOMPLETE = "INCOMPLETE"
    SKIPPED = "SKIPPED"


class HabitLogging(Base):
    __tablename__ = "habit_loggings"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))
    template_id = Column(ForeignKey("habit_templates.id"), nullable=False, index=True)
    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(Enum(Status), default=Status.COMPLETE)
    value = Column(Float, nullable=False)
    date = Column(Date, server_default=text("CURRENT_DATE"), nullable=False)
    log_note = Column(Text)
    logged_at = Column(DateTime(timezone=True), server_default=text("now()"))
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (
        UniqueConstraint("template_id", "user_id", "date", name="template_user_date_uc"),
        CheckConstraint("abs(value) < 'Infinity'::float8", name="habit_log_value_finite"),
    )
