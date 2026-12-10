from sqlalchemy import Column, Double, Text
from sqlalchemy.dialects.postgresql import ARRAY

from app.db.database import Base


class RateLimitHit(Base):
    __tablename__ = "rate_limit_hits"
    __table_args__ = {"prefixes": ["UNLOGGED"]}

    rule = Column(Text, primary_key=True)
    subject = Column(Text, primary_key=True)
    hits = Column(ARRAY(Double), nullable=False)
    expires_at = Column(Double, nullable=False)
