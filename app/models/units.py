from sqlalchemy import Column, Float, Text, Uuid, text

from app.db.database import Base


class Unit(Base):
    __tablename__ = "units"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))
    name = Column(Text, nullable=False)
    min_value = Column(Float, default=0, nullable=False)
    max_value = Column(Float, nullable=False)
    step_size = Column(Float, default=1)
    abbreviation = Column(Text)
