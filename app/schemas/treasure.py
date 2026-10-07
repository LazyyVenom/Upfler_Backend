from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class CardDrop(BaseModel):
    card_id: str
    count: int
    is_new_unlock: bool


class ChestOpeningResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tier: str
    drops: list[CardDrop]
    opened_at: datetime


class CardResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    category: str
    slot: str | None = None
    target_value: str | None = None
    required_count: int


class ChestConfigResponse(BaseModel):
    tier: str
    skin_cards: int
    pet_cards: int


class CatalogResponse(BaseModel):
    chests: list[ChestConfigResponse]
    cards: list[CardResponse]


class TreasureStats(BaseModel):
    total_chests_opened: int
    total_cards_collected: int


class TreasureMeResponse(BaseModel):
    chest_counts: dict[str, int]
    card_counts: dict[str, int]
    unlocked_card_ids: list[str]
    stats: TreasureStats
    can_claim_daily: bool


class DailyClaimResponse(BaseModel):
    tier: str
