from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)

from app.db.database import Base


class City(Base):
    __tablename__ = "cities"

    id = Column(Integer, primary_key=True, autoincrement=False)
    name = Column(Text, nullable=False)
    region = Column(Text, nullable=True)
    country_code = Column(String(2), nullable=False)
    population = Column(Integer, nullable=False, server_default="0")
    search_names = Column(Text, nullable=False)

    __table_args__ = (Index("ix_cities_country_population", "country_code", "population"),)


class NearProfile(Base):
    __tablename__ = "near_profiles"

    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    enabled = Column(Boolean, nullable=False, server_default=text("false"), default=False)
    enabled_at = Column(DateTime(timezone=True), nullable=True)
    adult_confirmed_at = Column(DateTime(timezone=True), nullable=True)
    eligible_on = Column(Date, nullable=True)
    city_id = Column(ForeignKey("cities.id"), nullable=True, index=True)
