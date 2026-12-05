import enum

from sqlalchemy import Boolean, Column, Enum, ForeignKey, Text, Uuid, text

from app.db.database import Base


class HabitType(enum.Enum):
    POSITIVE = "POSITIVE"
    NEGATIVE = "NEGATIVE"
    NEUTRAL = "NEUTRAL"


class HabitTemplate(Base):
    __tablename__ = "habit_templates"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"), index=True)
    category_id = Column(ForeignKey("categories.id"), nullable=False, index=True)
    creator_id = Column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    name = Column(Text, nullable=False)
    habit_type = Column(Enum(HabitType), default=HabitType.POSITIVE)
    is_approved = Column(Boolean, default=False)
    icon_id = Column(ForeignKey("icons.id"))
    unit_id = Column(ForeignKey("units.id"), nullable=False)
