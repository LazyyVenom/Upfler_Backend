from app.db.database import Base
from sqlalchemy import Column, Uuid, Text, Integer, Enum, text
import enum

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

class Levels(Base):
    __tablename__ = "levels"

    id = Column(Uuid,primary_key=True,server_default=text("gen_random_uuid()"))
    level_number = Column(Integer, nullable=False, unique=True)
    name = Column(Text, nullable=False)
    required_xp = Column(Integer, nullable=False)
    level_category = Column(Enum(LevelCategory), default=LevelCategory.STRAY)