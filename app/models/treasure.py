import enum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.db.database import Base


class ChestTier(enum.StrEnum):
    WOODEN = "WOODEN"
    IRON = "IRON"
    GOLD = "GOLD"


class CardCategory(enum.StrEnum):
    SKIN = "SKIN"
    PET = "PET"


class CollectibleCard(Base):
    __tablename__ = "collectible_cards"

    id = Column(String(64), primary_key=True)
    name = Column(String(100), nullable=False)
    category = Column(String(8), nullable=False, index=True)
    slot = Column(String(32), nullable=True)
    target_value = Column(String(64), nullable=True)
    required_count = Column(Integer, nullable=False, server_default="4", default=4)
    drop_weight = Column(Integer, nullable=False, server_default="100", default=100)
    is_active = Column(Boolean, nullable=False, server_default="true", default=True)


class UserChest(Base):
    __tablename__ = "user_chests"

    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    tier = Column(String(16), primary_key=True)
    count = Column(Integer, nullable=False, server_default="0", default=0)

    __table_args__ = (CheckConstraint("count >= 0", name="user_chests_count_non_negative"),)


class UserCard(Base):
    __tablename__ = "user_cards"

    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    card_id = Column(ForeignKey("collectible_cards.id"), primary_key=True)
    count = Column(Integer, nullable=False, server_default="0", default=0)
    unlocked_at = Column(DateTime(timezone=True), nullable=True)


class ChestOpening(Base):
    __tablename__ = "chest_openings"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    tier = Column(String(16), nullable=False)
    drops = Column(JSONB, nullable=False)
    opened_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)


class DailyChestClaim(Base):
    __tablename__ = "daily_chest_claims"

    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    claim_date = Column(Date, primary_key=True)
    tier = Column(String(16), nullable=False)
