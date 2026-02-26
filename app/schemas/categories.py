from pydantic import BaseModel
from uuid import UUID
from typing import Optional

class CategoriesResponse(BaseModel):
    id: UUID
    name: str
    description: Optional[str] = None
    icon_id: UUID