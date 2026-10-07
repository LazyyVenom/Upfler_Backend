import enum

from sqlalchemy import Column, DateTime, ForeignKey, String, UniqueConstraint, Uuid, text

from app.db.database import Base


class BookmarkTarget(enum.StrEnum):
    POST = "POST"
    HABIT_TEMPLATE = "HABIT_TEMPLATE"


class Bookmark(Base):
    __tablename__ = "bookmarks"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    target_type = Column(String(20), nullable=False)
    target_id = Column(Uuid, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", "target_type", "target_id", name="bookmark_target_uc"),
    )
