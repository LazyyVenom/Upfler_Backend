from datetime import date, datetime

from pydantic import BaseModel, ConfigDict


class RewardSummary(BaseModel):
    xp: int
    treats: int
    pet_xp: int
    chest_tier: str | None = None
    leveled_up: bool = False
    new_level: int | None = None


class RewardEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source_type: str
    source_id: str
    xp: int
    treats: int
    pet_xp: int
    chest_tier: str | None = None
    created_at: datetime


class WalletResponse(BaseModel):
    treats: int


class XpHistoryPoint(BaseModel):
    date: date
    xp: int
