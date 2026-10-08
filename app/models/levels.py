import enum

from sqlalchemy import Column, Enum, Integer, Text, Uuid, text

from app.db.database import Base


class LevelCategory(enum.Enum):
    STRAY = "STRAY"
    UNBLOODED = "UNBLOODED"
    BLOODED = "BLOODED"
    VETERAN = "VETERAN"
    ELITE = "ELITE"
    ALPHA = "ALPHA"
    APEX = "APEX"
    OVERLORD = "OVERLORD"
    ANCIENT = "ANCIENT"
    TITAN = "TITAN"


class Level(Base):
    __tablename__ = "levels"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))
    level_number = Column(Integer, nullable=False, unique=True)
    name = Column(Text, nullable=False)
    required_xp = Column(Integer, nullable=False)
    level_category = Column(Enum(LevelCategory), default=LevelCategory.STRAY)
