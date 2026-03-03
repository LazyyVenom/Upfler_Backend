from pydantic import BaseModel, ConfigDict


class ShortFollowersResponse(BaseModel):
    username: str
    name: str
    avatar_url: str
    you_follow: bool = False
    follows_you: bool = True


class ShortFollowingsResponse(BaseModel):
    username: str
    name: str
    avatar_url: str
    you_follow: bool = True
    follows_you: bool = False
