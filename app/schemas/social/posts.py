from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.posts import AttachmentType, ReactionType
from app.schemas.common_enums import PublishingType
from app.schemas.learnings import LearningCreate


class PostAttachmentCreate(BaseModel):
    attachment_type: AttachmentType
    habit_log_id: UUID | None = None
    learning_id: UUID | None = None
    goal_id: UUID | None = None
    task_id: UUID | None = None
    new_learning: LearningCreate | None = None
    snapshot_data: dict | None = None


class PostAttachmentResponse(BaseModel):
    id: UUID
    attachment_type: AttachmentType
    habit_log_id: UUID | None = None
    learning_id: UUID | None = None
    goal_id: UUID | None = None
    task_id: UUID | None = None
    snapshot_data: dict | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AuthorInfo(BaseModel):
    username: str
    name: str
    avatar_url: str | None = None
    level: int = 1
    tier_name: str = "Stray"


class ReactionsSummary(BaseModel):
    fire: int = 0
    clap: int = 0
    rocket: int = 0
    inspired: int = 0


class UserReactions(BaseModel):
    fire: bool = False
    clap: bool = False
    rocket: bool = False
    inspired: bool = False


class PostCreate(BaseModel):
    title: str | None = None
    content: str
    publishing_type: PublishingType = PublishingType.PUBLIC
    attachments: list[PostAttachmentCreate] = []


class PostUpdate(BaseModel):
    title: str | None = None
    content: str | None = None
    publishing_type: PublishingType | None = None


class PostResponse(BaseModel):
    id: UUID
    user_id: UUID
    title: str | None = None
    content: str
    publishing_type: PublishingType
    created_at: datetime
    updated_at: datetime | None = None
    attachments: list[PostAttachmentResponse] = []
    author: AuthorInfo
    reactions: ReactionsSummary = ReactionsSummary()
    user_reactions: UserReactions = UserReactions()
    is_bookmarked: bool = False

    model_config = ConfigDict(from_attributes=True)


class FeedListResponse(BaseModel):
    items: list[PostResponse]
    total: int


class ReactionToggleRequest(BaseModel):
    reaction_type: ReactionType


class ReactionToggleResponse(BaseModel):
    post_id: UUID
    reaction_type: ReactionType
    is_active: bool
    reactions: ReactionsSummary
    user_reactions: UserReactions
