from uuid import UUID

from pydantic import BaseModel


class ShortCategory(BaseModel):
    id: UUID
    name: str
    icon_url: str


class CategoriesResponse(ShortCategory):
    description: str | None = None
