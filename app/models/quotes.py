import enum

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy import text as sa_text

from app.db.database import Base


class QuoteCategory(enum.StrEnum):
    WISDOM = "WISDOM"
    SPIRIT = "SPIRIT"
    GENERAL = "GENERAL"


class Quote(Base):
    __tablename__ = "quotes"

    id = Column(Uuid, primary_key=True, server_default=sa_text("gen_random_uuid()"))
    text = Column(String(280), nullable=False)
    author = Column(String(100), nullable=True)
    category = Column(String(16), nullable=False, index=True)
    is_active = Column(Boolean, nullable=False, server_default="true", default=True)
    created_at = Column(DateTime(timezone=True), server_default=sa_text("now()"), nullable=False)

    __table_args__ = (UniqueConstraint("text", name="quote_text_uc"),)


class UserDailyQuote(Base):
    __tablename__ = "user_daily_quotes"

    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    quote_date = Column(Date, primary_key=True)
    quote_id = Column(ForeignKey("quotes.id", ondelete="CASCADE"), nullable=False)
