from sqlalchemy import Column, ForeignKey, Text, UniqueConstraint, Uuid, text

from app.db.database import Base


class SocialProfile(Base):
    __tablename__ = "social_profiles"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    platform = Column(Text, nullable=False)
    url = Column(Text, nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", "platform", name="social_profile_user_platform_uc"),
    )
