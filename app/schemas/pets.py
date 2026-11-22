from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.schemas.quotes import QuoteResponse

Nickname = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]


class PetSpeciesResponse(BaseModel):
    id: str
    name: str
    title: str | None
    description: str | None
    perk: str | None
    starter_available: bool
    unlock_card_id: str | None
    is_unlocked: bool


class PetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    species_id: str
    nickname: str
    is_primary: bool
    level: int
    xp: int
    vitality: int
    bond_points: int
    wisdom_points: int
    spirit_points: int
    last_fed_at: datetime | None
    last_interacted_at: datetime | None
    unlocked_at: datetime


class PetsMeResponse(BaseModel):
    pets: list[PetResponse]
    treats: int
    visited_today: bool
    quote: QuoteResponse | None


class QuotePetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    nickname: str
    species_id: str
    level: int


class PetQuoteResponse(BaseModel):
    quote: QuoteResponse | None
    pet: QuotePetResponse | None


class AdoptRequest(BaseModel):
    species_id: str
    nickname: Nickname | None = None
    method: Literal["TREATS", "CARDS"]


class RenameRequest(BaseModel):
    nickname: Nickname


class PetActionResponse(BaseModel):
    pet: PetResponse
    treats: int
    rewarded: bool
    leveled_up: bool
