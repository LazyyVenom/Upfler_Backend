from sqlalchemy import Column, DateTime, ForeignKey, Index, Text, Uuid, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import relationship

from app.db.database import Base


class PostComment(Base):
    __tablename__ = "post_comments"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))
    post_id = Column(ForeignKey("posts.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    content = Column(Text, nullable=False)
    mentions = Column(ARRAY(Text), nullable=False, server_default="{}", default=list)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)
    hidden_at = Column(DateTime(timezone=True), nullable=True)

    author = relationship("User", foreign_keys=[user_id])

    __table_args__ = (Index("ix_post_comments_post_created", "post_id", "created_at"),)
