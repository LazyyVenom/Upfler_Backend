from app.db.database import Base
from sqlalchemy import Column, Uuid, Text, ForeignKey, text

class SocialProfiles(Base):
    __tablename__ = "social_profiles"

    id = Column(Uuid,primary_key=True,server_default=text("gen_random_uuid()"))
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    platform = Column(Text, nullable=False)
    url = Column(Text, nullable=False)
