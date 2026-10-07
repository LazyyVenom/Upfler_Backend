from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, HttpUrl

Platform = Literal["GITHUB", "TWITTER", "LINKEDIN", "WEBSITE"]


class SocialProfileItem(BaseModel):
    platform: Platform
    url: HttpUrl


class SocialProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    platform: str
    url: str


def _unique_platforms(items: list[SocialProfileItem]) -> list[SocialProfileItem]:
    platforms = [item.platform for item in items]
    if len(set(platforms)) != len(platforms):
        raise ValueError("Duplicate platform")
    return items


SocialProfilesRequest = Annotated[
    list[SocialProfileItem], Field(max_length=4), AfterValidator(_unique_platforms)
]


class PasswordChange(BaseModel):
    current_password: str | None = None
    new_password: str = Field(min_length=8)


class AccountDelete(BaseModel):
    password: str | None = None


class UsernameAvailability(BaseModel):
    available: bool
