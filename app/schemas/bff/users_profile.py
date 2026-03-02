from pydantic import BaseModel
from typing import Optional, List
from app.schemas.categories import ShortCategory


class UserProfileResponse(BaseModel):
    name: str
    username: str
    bio: Optional[str]
    avatar_url: Optional[str] = None
    country_code: Optional[str]
    xp_points: int
    interests: List[ShortCategory]
