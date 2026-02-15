from app.db.database import Base
from sqlalchemy import Column, Uuid, Text

class Avatars(Base):
    __tablename__ = "avatars"

    id = Column(Uuid,primary_key=True,server_default="uuid_generate_v4()")
    url = Column(Text, nullable=False)
