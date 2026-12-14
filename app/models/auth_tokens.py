from sqlalchemy import Column, DateTime, ForeignKey, Index, String, Text, Uuid, text

from app.db.database import Base


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    family_id = Column(Uuid, nullable=False, index=True)
    parent_family_id = Column(Uuid, nullable=True)
    token_hash = Column(String(64), nullable=False, unique=True)
    auth_time = Column(DateTime(timezone=True), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    replaced_by_id = Column(ForeignKey("refresh_tokens.id", ondelete="SET NULL"), nullable=True)
    client = Column(String(16), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (
        Index(
            "ix_refresh_tokens_family_active",
            "family_id",
            postgresql_where=text("revoked_at IS NULL"),
        ),
        Index(
            "ix_refresh_tokens_parent_family_id",
            "parent_family_id",
            postgresql_where=text("parent_family_id IS NOT NULL"),
        ),
    )


class AppleIdentityToken(Base):
    __tablename__ = "apple_identity_tokens"

    token_hash = Column(String(64), primary_key=True)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)


class GoogleAuthCode(Base):
    __tablename__ = "google_auth_codes"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))
    code_hash = Column(String(64), nullable=False, unique=True)
    code_challenge = Column(String(43), nullable=False)
    platform = Column(String(16), nullable=False)
    google_sub = Column(Text, nullable=False)
    email = Column(Text, nullable=False)
    given_name = Column(Text, nullable=True)
    family_name = Column(Text, nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)
