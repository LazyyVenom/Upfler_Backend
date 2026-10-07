from pydantic import BaseModel


class XPStatus(BaseModel):
    xp: int
    level: int
    required_xp: int
    level_name: str
    tier: str
    current_level_xp: int
    next_level_xp: int | None = None
    xp_into_level: int
    xp_for_next_level: int | None = None
    is_max_level: bool
