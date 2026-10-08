from sqlalchemy import Column, ForeignKey, Text, Uuid, text

from app.db.database import Base


class Category(Base):
    __tablename__ = "categories"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))
    name = Column(Text, nullable=False)
    description = Column(Text)
    icon_id = Column(ForeignKey("icons.id"), nullable=False)
