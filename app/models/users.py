from db.database import Base
from sqlalchemy import Column, Integer, String, Boolean, Text, Uuid

class Users(Base):
    __tablename__ = "users"

    id = Column()