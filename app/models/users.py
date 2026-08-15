import enum

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
    func,
    text,
)

from app.db.database import Base


class AccountType(enum.Enum):
    ADMIN = "ADMIN"
    USER = "USER"
    MOD = "MOD"


class AccountStatus(enum.Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    DELETED = "DELETED"
    SUSPENDED = "SUSPENDED"


class User(Base):
    __tablename__ = "users"

    id = Column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()"), index=True
    )
    first_name = Column(Text, nullable=False)
    last_name = Column(Text)
    username = Column(Text, unique=True, index=True)
    password_hash = Column(Text, nullable=True)
    email = Column(Text, nullable=False, index=True)
    bio = Column(Text)
    account_type = Column(Enum(AccountType), default=AccountType.USER)
    account_status = Column(Enum(AccountStatus), default=AccountStatus.ACTIVE)
    avatar_id = Column(ForeignKey("avatars.id"))
    country_code = Column(String(2), index=True)
    email_verification_token = Column(Text)
    email_verified = Column(Boolean, default=False)
    password_reset_token = Column(Text)
    xp_points = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(
        DateTime(timezone=True), server_default=text("now()"), onupdate=func.now()
    )
    deleted_at = Column(DateTime(timezone=True))

    @property
    def name(self) -> str:
        if self.last_name:
            return f"{self.first_name} {self.last_name}"
        return self.first_name
