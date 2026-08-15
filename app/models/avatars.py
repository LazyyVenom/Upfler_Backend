from sqlalchemy import Column, Text, Uuid, text

from app.db.database import Base


class Avatar(Base):
    __tablename__ = "avatars"

    id = Column(Uuid,primary_key=True,server_default=text("gen_random_uuid()"))
    url = Column(Text, nullable=False)
