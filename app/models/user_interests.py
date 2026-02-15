from sqlalchemy import Column, ForeignKey, UniqueConstraint

from app.db.database import Base

class UserInterests(Base):
    __tablename__ = "user_interests"

    user_id = Column(ForeignKey("users.id"), primary_key=True, index=True)
    category_id = Column(ForeignKey("categories.id"), primary_key=True, index=True)
    
    __table_args__ = (
            UniqueConstraint('user_id', 'category_id', name='user_category_uc'),
        )