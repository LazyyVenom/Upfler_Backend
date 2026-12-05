from sqlalchemy import Column, DateTime, ForeignKey, UniqueConstraint, Uuid, text

from app.db.database import Base


class Follow(Base):
    __tablename__ = "follows"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))
    follower_id = Column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    following_id = Column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("follower_id", "following_id", name="following_follower_uc"),
    )
