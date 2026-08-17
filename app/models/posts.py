import enum

from sqlalchemy import (
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.db.database import Base
from app.schemas.common_enums import PublishingType


class AttachmentType(enum.Enum):
    HABIT_LOG = "HABIT_LOG"
    LEARNING = "LEARNING"
    GOAL = "GOAL"
    TASK = "TASK"


class ReactionType(enum.Enum):
    FIRE = "FIRE"
    CLAP = "CLAP"
    ROCKET = "ROCKET"
    INSPIRED = "INSPIRED"


class Post(Base):
    __tablename__ = "posts"

    id = Column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()"), index=True
    )
    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(Text, nullable=True)
    content = Column(Text, nullable=False)
    publishing_type = Column(
        Enum(PublishingType), default=PublishingType.PUBLIC, nullable=False, index=True
    )
    created_at = Column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
    updated_at = Column(
        DateTime(timezone=True), server_default=text("now()"), onupdate=func.now()
    )
    deleted_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    author = relationship("User", foreign_keys=[user_id])
    attachments = relationship(
        "PostAttachment", back_populates="post", cascade="all, delete-orphan"
    )
    reactions = relationship(
        "PostReaction", back_populates="post", cascade="all, delete-orphan"
    )


class PostAttachment(Base):
    __tablename__ = "post_attachments"

    id = Column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()"), index=True
    )
    post_id = Column(
        ForeignKey("posts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    attachment_type = Column(Enum(AttachmentType), nullable=False, index=True)

    # Specific foreign keys for relational querying
    habit_log_id = Column(
        ForeignKey("habit_loggings.id", ondelete="SET NULL"), nullable=True, index=True
    )
    learning_id = Column(
        ForeignKey("learnings.id", ondelete="SET NULL"), nullable=True, index=True
    )
    goal_id = Column(
        ForeignKey("goals.id", ondelete="SET NULL"), nullable=True, index=True
    )
    task_id = Column(
        ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True, index=True
    )

    # Point-in-time snapshot for immutable metrics
    snapshot_data = Column(JSONB, nullable=True)

    created_at = Column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )

    # Relationships
    post = relationship("Post", back_populates="attachments")
    habit_log = relationship("HabitLogging", foreign_keys=[habit_log_id])
    learning = relationship("Learning", foreign_keys=[learning_id])
    goal = relationship("Goal", foreign_keys=[goal_id])
    task = relationship("Task", foreign_keys=[task_id])


class PostReaction(Base):
    __tablename__ = "post_reactions"

    id = Column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()"), index=True
    )
    post_id = Column(
        ForeignKey("posts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id = Column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reaction_type = Column(Enum(ReactionType), nullable=False)
    created_at = Column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )

    # Relationships
    post = relationship("Post", back_populates="reactions")
    user = relationship("User", foreign_keys=[user_id])

    __table_args__ = (
        UniqueConstraint(
            "post_id", "user_id", "reaction_type", name="post_user_reaction_uc"
        ),
    )
