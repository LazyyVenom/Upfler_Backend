from sqlalchemy import Column, ForeignKey

from app.db.database import Base


class UserInterest(Base):
    __tablename__ = "user_interests"

    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    category_id = Column(ForeignKey("categories.id"), primary_key=True, index=True)
