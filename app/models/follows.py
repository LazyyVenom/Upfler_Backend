from sqlalchemy import Column, Uuid, DateTime, ForeignKey, UniqueConstraint, func, text

from app.db.database import Base

class Follows(Base):
    __tablename__ = "follows"
    
    id = Column(Uuid, primary_key=True,server_default=text("gen_random_uuid()"))
    follower_id = Column(ForeignKey("users.id"), index=True)
    following_id = Column(ForeignKey("users.id"), index=True)
    created_at = Column(DateTime(timezone=True), default=func.now())
    
    __table_args__ = (
            UniqueConstraint('follower_id', 'following_id', name='following_follower_uc')
        )