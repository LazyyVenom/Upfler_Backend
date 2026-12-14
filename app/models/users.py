import enum

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import relationship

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

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"), index=True)
    first_name = Column(Text, nullable=False)
    last_name = Column(Text)
    username = Column(Text, unique=True, index=True)
    password_hash = Column(Text, nullable=True)
    email = Column(Text, nullable=True, index=True)
    bio = Column(Text)
    account_type = Column(Enum(AccountType), default=AccountType.USER)
    account_status = Column(Enum(AccountStatus), default=AccountStatus.ACTIVE)
    country_code = Column(String(2), index=True)
    email_verified = Column(Boolean, default=False)
    xp_points = Column(Integer, default=0)
    google_sub = Column(Text, nullable=True, unique=True)
    apple_sub = Column(Text, nullable=True, unique=True)
    apple_refresh_token = Column(Text, nullable=True)
    timezone = Column(Text, nullable=False, server_default="UTC", default="UTC")
    accent_color = Column(String(16), nullable=True)
    theme = Column(String(8), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"), onupdate=func.now())
    deleted_at = Column(DateTime(timezone=True))
    user_avatar = relationship(
        "UserAvatar", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index(
            "uq_users_verified_email_lower",
            text("lower(email)"),
            unique=True,
            postgresql_where=text("account_status <> 'DELETED' AND email_verified IS TRUE"),
        ),
    )

    @property
    def name(self) -> str:
        if self.last_name:
            return f"{self.first_name} {self.last_name}"
        return self.first_name
