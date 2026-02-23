from pydantic import BaseModel, EmailStr
from typing import Optional


class UserResponse(BaseModel):
    email: EmailStr
    username: str
    first_name: str
    last_name: str
    bio: Optional[str]
    avatar_url: Optional[str]
    country_code: Optional[str]
    xp_points: int


class UserPatch(BaseModel):
    email: Optional[EmailStr]
    username: Optional[str]
    first_name: Optional[str]
    last_name: Optional[str]
    bio: Optional[str]
    avatar_id: Optional[str]
    country_code: Optional[str]


class UserSearch(BaseModel):
    username: str
    first_name: str
    last_name: str
    avatar_url: str


class UserSearchRequest(BaseModel):
    as_per_interest: Optional[bool] = True
    query: Optional[str]
