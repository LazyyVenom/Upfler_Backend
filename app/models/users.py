from db.database import Base
from sqlalchemy import Column, Integer, String, TIMESTAMP, Boolean, text

class Users(Base):
    __tablename__ = "users"

