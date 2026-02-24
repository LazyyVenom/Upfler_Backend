from sqlalchemy import (
    Column,
    ForeignKey,
    Uuid,
    text,
    UniqueConstraint,
    Enum,
    Float,
    Boolean,
    DateTime,
)
from app.db.database import Base
from app.schemas.common_enums import PublishingType, TargetType


class UserHabit(Base):
    __tablename__ = "user_habits"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))
    template_id = Column(ForeignKey("habit_templates.id"), nullable=False, index=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    publishing_type = Column(Enum(PublishingType), default=PublishingType.PUBLIC)
    target_value = Column(Float, nullable=False)
    is_active = Column(Boolean, default=True)
    target_type = Column(Enum(TargetType), default=TargetType.DAILY)
    created_at = Column(DateTime(timezone=True), server_default="now()")

    __table_args__ = (
        UniqueConstraint("template_id", "user_id", name="template_user_uc"),
    )
