from app.db.database import Base
from sqlalchemy import Column, Uuid, Text, text, ForeignKey, Enum, Boolean
import enum


class HabitType(enum.Enum):
    POSITIVE = "POSITIVE"
    NEGATIVE = "NEGATIVE"
    NEUTRAL = "NEUTRAL"


class HabitTemplate(Base):
    __tablename__ = "habit_templates"

    id = Column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()"), index=True
    )
    category_id = Column(ForeignKey("categories.id"), nullable=False, index=True)
    creator_id = Column(ForeignKey("users.id"), nullable=False)
    name = Column(Text, nullable=False)
    icon_id = Column(ForeignKey("icons.id"))
    habit_type = Column(Enum(HabitType), default=HabitType.POSITIVE)
    is_approved = Column(Boolean, default=False)
    unit_id = Column(ForeignKey("units.id"), nullable=False)
