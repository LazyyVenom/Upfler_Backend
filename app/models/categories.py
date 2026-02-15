from sqlalchemy import Column, Uuid, ForeignKey, Text

from app.db.database import Base

class Categories(Base):
    __tablename__ = "categories"

    id = Column(Uuid, primary_key=True, server_default="uuid_generate_v4()")
    name = Column(Text, nullable=False)
    description = Column(Text)
    icon_id = Column(ForeignKey("icons.id"), nullable=False)