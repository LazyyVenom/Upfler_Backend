from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, StringConstraints

from app.schemas.social.author import AuthorInfo

COMMENT_MAX_LENGTH = 2000


class CommentCreate(BaseModel):
    content: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=COMMENT_MAX_LENGTH)
    ]


class CommentResponse(BaseModel):
    id: UUID
    post_id: UUID
    content: str
    mentions: list[str] = []
    created_at: datetime
    author: AuthorInfo
    can_delete: bool = False


class CommentListResponse(BaseModel):
    items: list[CommentResponse]
    total: int
