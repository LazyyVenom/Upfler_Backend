from sqlalchemy import Boolean, Column, DateTime, Enum, ForeignKey, Text, Uuid, text

from app.db.database import Base
from app.models.enums import PublishingType


class Task(Base):
    __tablename__ = "tasks"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"), index=True)
    user_id = Column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(Text, nullable=False)
    completed = Column(Boolean, default=False, server_default=text("false"), nullable=False)
    publishing_type = Column(Enum(PublishingType), default=PublishingType.PRIVATE)
    end_time = Column(DateTime(timezone=True))
    completed_at = Column(DateTime(timezone=True), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
