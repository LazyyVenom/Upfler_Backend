from sqlalchemy import Column, DateTime, Enum, ForeignKey, Text, Uuid, func, text
from sqlalchemy.orm import relationship

from app.db.database import Base
from app.models.enums import PublishingType


class Learning(Base):
    __tablename__ = "learnings"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"), index=True)
    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(Text, nullable=False)
    takeaway = Column(Text, nullable=False)
    category = Column(Text, nullable=True, index=True)
    publishing_type = Column(
        Enum(PublishingType),
        nullable=False,
        default=PublishingType.PRIVATE,
        server_default=PublishingType.PRIVATE.name,
    )
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=text("now()"),
        onupdate=func.now(),
        nullable=False,
    )
    deleted_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User", foreign_keys=[user_id])
