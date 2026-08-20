from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class AvatarAssetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    slug: str
    slot: str
    name: str
    tier: str
    required_value: int = 0
    color_channel: Optional[str] = None
    is_unlocked: bool = True


class AvatarManifestResponse(BaseModel):
    items_by_slot: Dict[str, List[AvatarAssetResponse]]


class AvatarSaveRequest(BaseModel):
    loadout: Dict[str, Any] = Field(..., description="Equipped slot slugs and active colors")
    svg_data: str = Field(..., description="Pre-rendered SVG data URI")


class UserAvatarResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    loadout: Dict[str, Any]
    svg_data: str
    version: int
