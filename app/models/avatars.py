import enum
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.db.database import Base


class AssetSlot(str, enum.Enum):
    """Avatar customization slots."""

    SKIN_TONE = "skinTone"
    HEAD_SHAPE = "headShape"
    HAIR_STYLE = "hairStyle"
    EYES = "eyes"
    EYEBROWS = "eyebrows"
    MOUTH = "mouth"
    FACIAL_HAIR = "facialHair"
    HEADWEAR = "headwear"
    GLASSES = "glasses"
    ACCESSORY = "accessory"
    BACKGROUND = "background"
    AURA = "aura"


class AssetTier(str, enum.Enum):
    """Unlock progression & access tiers."""

    FREE = "FREE"
    PREMIUM = "PREMIUM"
    STREAK = "STREAK"
    LEVEL = "LEVEL"
    ACHIEVEMENT = "ACHIEVEMENT"
    CARD = "CARD"


class AvatarAsset(Base):
    """
    Master catalog of all avatar equipment and accessories.
    New items can be introduced via database seeds without code redeployments.
    """

    __tablename__ = "avatar_assets"
    __table_args__ = (
        UniqueConstraint("slot", "slug", name="uq_avatar_asset_slot_slug"),
    )

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))
    slot = Column(String(32), nullable=False, index=True)
    slug = Column(String(64), nullable=False, index=True)
    name = Column(String(100), nullable=False)

    tier = Column(String(20), default=AssetTier.FREE.value, nullable=False)
    required_value = Column(Integer, default=0, nullable=False)

    color_channel = Column(String(32), nullable=True)

    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))


class UserAvatar(Base):
    """
    Stores a user's active avatar state and pre-rendered vector cache.
    """

    __tablename__ = "user_avatars"

    user_id = Column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )

    loadout = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    svg_data = Column(Text, nullable=False)
    version = Column(Integer, default=1, nullable=False)

    updated_at = Column(
        DateTime(timezone=True), server_default=text("now()"), onupdate=text("now()")
    )

    user = relationship("User", back_populates="user_avatar")

