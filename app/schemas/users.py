from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.utils.username import UsernameStr


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    email: EmailStr
    username: str
    first_name: str
    last_name: str | None = None
    bio: str | None = None
    avatar_url: str | None = None
    country_code: str | None = None
    xp_points: int


class UserPatch(BaseModel):
    email: EmailStr | None = None
    username: UsernameStr | None = None
    first_name: str | None = Field(default=None, min_length=1, max_length=50)
    last_name: str | None = Field(default=None, max_length=50)
    bio: str | None = Field(default=None, max_length=500)
    avatar_id: UUID | None = None
    country_code: str | None = Field(default=None, min_length=2, max_length=2)


class UserSearch(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    username: str
    first_name: str
    last_name: str | None = None
    avatar_url: str | None = None
