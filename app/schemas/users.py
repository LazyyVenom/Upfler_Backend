from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.account import SocialProfileResponse
from app.schemas.auth import NormalizedEmail
from app.utils.dates import VALID_TIMEZONES, canonicalize_timezone
from app.utils.username import UsernameStr

AccentId = Literal["zinc", "indigo", "violet", "blue", "cyan", "emerald", "amber", "rose"]
ThemeMode = Literal["light", "dark", "system"]


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    email: str
    username: str | None = None
    first_name: str
    last_name: str | None = None
    bio: str | None = None
    avatar_url: str | None = None
    country_code: str | None = None
    xp_points: int
    accent_color: str | None = None
    theme: str | None = None
    timezone: str = "UTC"
    has_password: bool = False
    social_profiles: list[SocialProfileResponse] = []


class UserPatch(BaseModel):
    email: NormalizedEmail | None = None
    username: UsernameStr | None = None
    first_name: str | None = Field(default=None, min_length=1, max_length=50)
    last_name: str | None = Field(default=None, max_length=50)
    bio: str | None = Field(default=None, max_length=500)
    country_code: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    accent_color: AccentId | None = None
    theme: ThemeMode | None = None
    timezone: str | None = None
    current_password: str | None = Field(default=None, max_length=256)

    @field_validator("email", "username", "first_name")
    @classmethod
    def reject_null(cls, value, info):
        if value is None:
            raise ValueError(f"{info.field_name} cannot be null")
        return value

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value):
        if value is None:
            raise ValueError("Timezone cannot be null")
        canonical = canonicalize_timezone(value)
        if canonical not in VALID_TIMEZONES:
            raise ValueError("Unknown timezone")
        return canonical


class UserSearch(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    username: str
    first_name: str
    last_name: str | None = None
    avatar_url: str | None = None
    is_following: bool = False
