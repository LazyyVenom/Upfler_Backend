import enum
from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class CityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    region: str | None = None
    country_code: str


class NearSettings(BaseModel):
    enabled: bool = False
    adult_confirmed: bool = False
    eligible_on: date | None = None
    city: CityOut | None = None


class NearSettingsUpdate(BaseModel):
    city_id: int
    birth_date: date | None = None


class NearSectionKind(enum.StrEnum):
    SAME_CITY = "same_city"
    SIMILAR_CITY = "similar_city"
    SAME_COUNTRY = "same_country"


class NearHabit(BaseModel):
    id: UUID
    name: str


class NearPerson(BaseModel):
    username: str
    name: str
    avatar_url: str | None = None
    streak: int = 0
    logged_today: bool = False
    habits: list[NearHabit]
    you_follow: bool = False
    follows_you: bool = False


class NearSection(BaseModel):
    kind: NearSectionKind
    people: list[NearPerson]


class NearPeople(BaseModel):
    city: CityOut
    habits: list[NearHabit]
    sections: list[NearSection]


class NearHabitCount(BaseModel):
    enabled: bool
    count: int = 0
