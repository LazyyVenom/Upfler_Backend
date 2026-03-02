from app.db.database import Base
from sqlalchemy import Column, Uuid, Text, text

class Icon(Base):
    __tablename__ = "icons"

    id = Column(Uuid,primary_key=True,server_default=text("gen_random_uuid()"),index=True)
    name = Column(Text, nullable=False)
    url = Column(Text, nullable=False)
    # dark_theme_url = Column(Text, nullable=False)
    # category = Column(Text, nullable=False)