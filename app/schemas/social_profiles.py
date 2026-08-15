from uuid import UUID

from pydantic import BaseModel


class SocialProfileResponse(BaseModel):
    id: UUID
    platform: str
    url: str