from pydantic import BaseModel
from typing import Optional, List
from app.schemas.categories import ShortCategory
from app.schemas.xp import XPStatus
from app.schemas.habits import HabitProgress, HabitTemplateResponse
from app.schemas.social_profiles import SocialProfileResponse


class UserProfileResponse(BaseModel):
    name: str
    username: str
    bio: Optional[str]
    mine: bool = False
    avatar_url: Optional[str] = None
    followers: int = 0
    following: int = 0
    country_code: Optional[str]
    xp_status: XPStatus
    user_progress: List[HabitProgress]
    habit_templates: List[HabitTemplateResponse]
    interests: List[ShortCategory]
    social_profiles: List[SocialProfileResponse]
