from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import PublishingType
from app.models.posts import AttachmentType, ReactionType
from app.schemas.learnings import LearningCreate
from app.schemas.social.author import AuthorInfo


class PostAttachmentCreate(BaseModel):
    attachment_type: AttachmentType
    habit_log_id: UUID | None = None
    learning_id: UUID | None = None
    goal_id: UUID | None = None
    task_id: UUID | None = None
    new_learning: LearningCreate | None = None

    @model_validator(mode="after")
    def _single_target(self):
        targets = {
            AttachmentType.HABIT_LOG: self.habit_log_id,
            AttachmentType.LEARNING: self.learning_id or self.new_learning,
            AttachmentType.GOAL: self.goal_id,
            AttachmentType.TASK: self.task_id,
        }
        if targets.pop(self.attachment_type) is None:
            raise ValueError(f"{self.attachment_type.value} attachment needs its id")
        if any(value is not None for value in targets.values()):
            raise ValueError("Attachment has ids for another type")
        if self.learning_id is not None and self.new_learning is not None:
            raise ValueError("Use either learning_id or new_learning")
        return self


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
    title: str | None = Field(default=None, max_length=200)
    content: str = Field(default="", max_length=10_000)
    publishing_type: PublishingType = PublishingType.PUBLIC
    attachments: list[PostAttachmentCreate] = Field(default=[], max_length=10)

    @model_validator(mode="after")
    def _not_empty(self):
        self.title = (self.title or "").strip() or None
        self.content = self.content.strip()
        if not (self.title or self.content or self.attachments):
            raise ValueError("A post needs a title, text or an attachment")
        return self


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
    comments_count: int = 0
    mentions: list[str] = []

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
