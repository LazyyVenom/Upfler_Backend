from pydantic import BaseModel
from typing import Optional, List, Dict
from app.schemas.categories import ShortCategory
from app.schemas.xp import XPStatus
from app.schemas.habits import HabitProgress, HabitTemplateResponse
from app.schemas.social_profiles import SocialProfileResponse
from app.schemas.tasks import TaskShortResponse
from app.schemas.goals import GoalShortResponse
from app.schemas.common_enums import PublishingType


class UserProfileResponse(BaseModel):
    name: str
    username: str
    bio: Optional[str]
    mine: bool = False
    avatar_url: Optional[str] = None
    followers: int = 0
    following: int = 0
    follows_you: bool = False
    you_follow: bool = False
    country_code: Optional[str]
    xp_status: XPStatus
    habit_templates: List[HabitTemplateResponse]
    interests: List[ShortCategory]
    social_profiles: List[SocialProfileResponse]
    user_progress: Dict[PublishingType, List[HabitProgress]]
    goals: Dict[PublishingType, List[GoalShortResponse]]
    tasks: Dict[PublishingType, List[TaskShortResponse]]
