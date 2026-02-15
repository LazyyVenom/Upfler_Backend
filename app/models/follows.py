from sqlalchemy import Column, Uuid, Text

from app.db.database import Base
from app.models.users import Users

class Follows(Base):
    __tablename__ = "follows"
