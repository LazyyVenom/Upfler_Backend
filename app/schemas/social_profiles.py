from pydantic import BaseModel
from uuid import UUID

class SocialProfileResponse(BaseModel):
    id: UUID
    platform: str
    url: str