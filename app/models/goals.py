from sqlalchemy import Column, DateTime, Enum, ForeignKey, Text, Uuid, text

from app.db.database import Base
from app.models.enums import PublishingType


class Goal(Base):
    __tablename__ = "goals"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"), index=True)
    user_id = Column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(Text, nullable=False)
    description = Column(Text)
    quote = Column(Text)
    publishing_type = Column(Enum(PublishingType), default=PublishingType.PRIVATE)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
