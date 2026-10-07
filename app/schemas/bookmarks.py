from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.models.bookmarks import BookmarkTarget


class BookmarkAuthor(BaseModel):
    username: str
    name: str
    avatar_url: str | None = None


class BookmarkItem(BaseModel):
    id: UUID
    target_type: BookmarkTarget
    target_id: UUID
    created_at: datetime
    title: str | None = None
    content: str | None = None
    author: BookmarkAuthor | None = None
    category_name: str | None = None
