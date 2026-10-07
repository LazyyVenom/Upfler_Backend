from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)

from app.db.database import Base


class PetSpecies(Base):
    __tablename__ = "pet_species"

    id = Column(String(32), primary_key=True)
    name = Column(String(64), nullable=False)
    title = Column(String(100), nullable=True)
    description = Column(Text, nullable=True)
    perk = Column(Text, nullable=True)
    starter_available = Column(Boolean, nullable=False, server_default="false", default=False)
    unlock_card_id = Column(ForeignKey("collectible_cards.id"), nullable=True)
    sort_order = Column(Integer, nullable=False, server_default="0", default=0)


class UserPet(Base):
    __tablename__ = "user_pets"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    species_id = Column(ForeignKey("pet_species.id"), nullable=False)
    nickname = Column(String(40), nullable=False)
    is_primary = Column(Boolean, nullable=False, server_default="false", default=False)
    level = Column(Integer, nullable=False, server_default="1", default=1)
    xp = Column(Integer, nullable=False, server_default="0", default=0)
    vitality = Column(Integer, nullable=False, server_default="70", default=70)
    bond_points = Column(Integer, nullable=False, server_default="0", default=0)
    wisdom_points = Column(Integer, nullable=False, server_default="0", default=0)
    spirit_points = Column(Integer, nullable=False, server_default="0", default=0)
    last_fed_at = Column(DateTime(timezone=True), nullable=True)
    last_interacted_at = Column(DateTime(timezone=True), nullable=True)
    unlocked_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", "species_id", name="user_pet_species_uc"),
        CheckConstraint("vitality BETWEEN 0 AND 100", name="user_pet_vitality_range"),
        Index(
            "ux_user_pets_one_primary",
            "user_id",
            unique=True,
            postgresql_where=text("is_primary"),
        ),
    )


class PetDailyVisit(Base):
    __tablename__ = "pet_daily_visits"

    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    visit_date = Column(Date, primary_key=True)
