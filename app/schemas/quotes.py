from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.quotes import QuoteCategory


class QuoteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    text: str
    author: str | None
    category: QuoteCategory
