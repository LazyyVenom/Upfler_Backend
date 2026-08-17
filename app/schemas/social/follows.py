
from pydantic import BaseModel, ConfigDict


class ShortFollowersResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    username: str
    name: str
    avatar_url: str | None = None
    you_follow: bool = False
    follows_you: bool = True


class ShortFollowingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    username: str
    name: str
    avatar_url: str | None = None
    you_follow: bool = True
    follows_you: bool = False


class SuggestedUserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    username: str
    name: str
    avatar_url: str | None = None
    bio: str | None = None
    xp_points: int = 0
