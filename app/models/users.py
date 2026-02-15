from sqlalchemy import Column, Integer, String, Boolean, Text, Uuid, Enum, ForeignKey, DateTime, func
import enum

from app.db.database import Base
from app.models.avatars import Avatars

class AccountType(enum.Enum):
    ADMIN = "ADMIN"
    USER = "USER"
    MOD = "MOD"

class AccountStatus(enum.Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    DELETED = "DELETED"
    SUSPENDED = "SUSPENDED"

class Users(Base):
    __tablename__ = "users"

    id = Column(Uuid,primary_key=True,server_default="uuid_generate_v4()",index=True)
    first_name = Column(Text, nullable=False)
    last_name = Column(Text)
    username = Column(Text, unique=True, index=True)
    password_hash = Column(Text, nullable=False)
    email = Column(Text, nullable=False, index=True)
    bio = Column(Text)
    account_type = Column(Enum(AccountType), default=AccountType.USER)
    account_status = Column(Enum(AccountStatus), default=AccountStatus.ACTIVE)
    avatar_id = Column(ForeignKey(Avatars.id))
    country_code = Column(String(2), index=True)
    email_verification_token = Column(Text)
    email_verified = Column(Boolean, default=False)
    password_reset_token = Column(Text)
    xp_points = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    