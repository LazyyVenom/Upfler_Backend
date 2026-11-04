from pydantic import BaseModel

from app.models.enums import PublishingType
from app.schemas.account import SocialProfileResponse
from app.schemas.categories import ShortCategory
from app.schemas.goals import GoalShortResponse
from app.schemas.habits import HabitProgress, HabitTemplateResponse
from app.schemas.learnings import LearningResponse
from app.schemas.tasks import TaskShortResponse
from app.schemas.trackers import TrackerResponse
from app.schemas.xp import XPStatus


class UserProfileResponse(BaseModel):
    name: str
    username: str
    bio: str | None
    mine: bool = False
    avatar_url: str | None = None
    followers: int = 0
    following: int = 0
    follows_you: bool = False
    you_follow: bool = False
    country_code: str | None
    xp_status: XPStatus
    habit_templates: list[HabitTemplateResponse]
    interests: list[ShortCategory]
    social_profiles: list[SocialProfileResponse]
    user_progress: dict[PublishingType, list[HabitProgress]]
    goals: dict[PublishingType, list[GoalShortResponse]]
    tasks: dict[PublishingType, list[TaskShortResponse]]
    progress_trackers: dict[PublishingType, list[TrackerResponse]]
    learnings: dict[PublishingType, list[LearningResponse]]
