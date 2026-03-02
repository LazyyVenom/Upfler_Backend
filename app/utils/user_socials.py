from app.models.social_profiles import SocialProfile
from app.schemas.social_profiles import SocialProfileResponse
from sqlalchemy.orm import Session
from uuid import UUID

def get_user_socials(db: Session, user_id: UUID) -> SocialProfileResponse:
    query = db.query(SocialProfile).filter(SocialProfile.user_id == user_id)
    return query.all()