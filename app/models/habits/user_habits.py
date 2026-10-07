from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    UniqueConstraint,
    Uuid,
    text,
)

from app.db.database import Base
from app.models.enums import PublishingType, TargetType


class UserHabit(Base):
    __tablename__ = "user_habits"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))
    template_id = Column(ForeignKey("habit_templates.id"), nullable=False, index=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    publishing_type = Column(Enum(PublishingType), default=PublishingType.PUBLIC)
    target_value = Column(Float, nullable=False)
    is_active = Column(Boolean, default=True)
    target_type = Column(Enum(TargetType), default=TargetType.DAILY)
    current_streak_count = Column(Integer, default=0, nullable=False)
    longest_streak_count = Column(Integer, default=0, nullable=False)
    current_streak_start_date = Column(Date)
    last_logged_date = Column(Date)
    last_completed_period = Column(Date)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("template_id", "user_id", name="template_user_uc"),
        CheckConstraint(
            "abs(target_value) < 'Infinity'::float8", name="user_habit_target_finite"
        ),
    )
