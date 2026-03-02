from pydantic import BaseModel
from uuid import UUID
from typing import Optional


class ShortCategory(BaseModel):
    id: UUID
    name: str
    icon_url: str


class CategoriesResponse(ShortCategory):
    description: Optional[str] = None
