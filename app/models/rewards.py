import enum

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)

from app.db.database import Base


class RewardSource(enum.StrEnum):
    TASK_COMPLETE = "TASK_COMPLETE"
    HABIT_COMPLETE = "HABIT_COMPLETE"
    STREAK_DAY = "STREAK_DAY"
    LEARNING_CREATE = "LEARNING_CREATE"
    FOCUS_SESSION = "FOCUS_SESSION"
    LEVEL_UP = "LEVEL_UP"
    STARTER_PACK = "STARTER_PACK"
    DAILY_CHEST = "DAILY_CHEST"
    PET_INTERACT = "PET_INTERACT"
    ADMIN_GRANT = "ADMIN_GRANT"


class RewardEvent(Base):
    __tablename__ = "reward_events"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    source_type = Column(String(32), nullable=False)
    source_id = Column(Text, nullable=False)
    xp = Column(Integer, nullable=False, default=0, server_default="0")
    treats = Column(Integer, nullable=False, default=0, server_default="0")
    pet_xp = Column(Integer, nullable=False, default=0, server_default="0")
    chest_tier = Column(String(16), nullable=True)
    pet_id = Column(ForeignKey("user_pets.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", "source_type", "source_id", name="reward_event_source_uc"),
        Index("ix_reward_events_user_created", "user_id", "created_at"),
    )


class UserWallet(Base):
    __tablename__ = "user_wallets"

    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    treats = Column(Integer, nullable=False, default=0, server_default="0")
    updated_at = Column(
        DateTime(timezone=True), server_default=text("now()"), onupdate=func.now()
    )

    __table_args__ = (CheckConstraint("treats >= 0", name="wallet_treats_non_negative"),)
