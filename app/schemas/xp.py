from pydantic import BaseModel


class XPStatus(BaseModel):
    xp: int
    level: int
    required_xp: int
    level_name: str
    tier: str