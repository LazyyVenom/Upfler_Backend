from app.db.database import Base
from sqlalchemy import Column, Uuid, Text, text

class Avatars(Base):
    __tablename__ = "avatars"

    id = Column(Uuid,primary_key=True,server_default=text("gen_random_uuid()"))
    url = Column(Text, nullable=False)
