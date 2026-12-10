import enum

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.db.database import Base


class NotificationType(enum.StrEnum):
    FOLLOW = "FOLLOW"
    REACTION = "REACTION"
    LEVEL_UP = "LEVEL_UP"
    SYSTEM = "SYSTEM"
    COMMENT = "COMMENT"
    MENTION = "MENTION"


class NotificationCategory(enum.StrEnum):
    SOCIAL = "SOCIAL"
    PROGRESS = "PROGRESS"
    SYSTEM = "SYSTEM"


CATEGORY_BY_TYPE = {
    NotificationType.FOLLOW: NotificationCategory.SOCIAL,
    NotificationType.REACTION: NotificationCategory.SOCIAL,
    NotificationType.LEVEL_UP: NotificationCategory.PROGRESS,
    NotificationType.SYSTEM: NotificationCategory.SYSTEM,
    NotificationType.COMMENT: NotificationCategory.SOCIAL,
    NotificationType.MENTION: NotificationCategory.SOCIAL,
}


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    actor_id = Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    type = Column(String(16), nullable=False)
    category = Column(String(16), nullable=False)
    entity_key = Column(Text, nullable=False, server_default="")
    payload = Column(JSONB, nullable=True)
    read_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "user_id", "actor_id", "type", "entity_key", name="notification_dedupe_uc"
        ),
        Index("ix_notifications_user_created", "user_id", "created_at"),
        Index(
            "ix_notifications_mention_entity",
            "entity_key",
            postgresql_where=text("type = 'MENTION'"),
        ),
    )


class NotificationPreferences(Base):
    __tablename__ = "notification_preferences"

    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    social_alerts = Column(Boolean, nullable=False, server_default="true", default=True)
    streak_reminders = Column(Boolean, nullable=False, server_default="true", default=True)
