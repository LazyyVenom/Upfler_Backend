"""Add posts, post_attachments, post_reactions, and learnings tables

Revision ID: c2e91a783d41
Revises: b1f4c7a92e30
Create Date: 2026-08-17 17:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "c2e91a783d41"
down_revision: str | Sequence[str] | None = "b1f4c7a92e30"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "learnings",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("takeaway", sa.Text(), nullable=False),
        sa.Column("category", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_learnings_id"), "learnings", ["id"], unique=False)
    op.create_index(op.f("ix_learnings_user_id"), "learnings", ["user_id"], unique=False)
    op.create_index(op.f("ix_learnings_category"), "learnings", ["category"], unique=False)

    publishing_type_enum = postgresql.ENUM(
        "PUBLIC", "FRIENDS", "PRIVATE", name="publishingtype", create_type=False
    )
    op.create_table(
        "posts",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("publishing_type", publishing_type_enum, server_default="PUBLIC", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_posts_id"), "posts", ["id"], unique=False)
    op.create_index(op.f("ix_posts_user_id"), "posts", ["user_id"], unique=False)
    op.create_index(op.f("ix_posts_publishing_type"), "posts", ["publishing_type"], unique=False)

    attachment_type_enum = postgresql.ENUM(
        "HABIT_LOG", "LEARNING", "GOAL", "TASK", name="attachmenttype", create_type=False
    )
    op.execute(
        "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'attachmenttype') THEN "
        "CREATE TYPE attachmenttype AS ENUM ('HABIT_LOG', 'LEARNING', 'GOAL', 'TASK'); END IF; END $$;"
    )

    op.create_table(
        "post_attachments",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column("attachment_type", attachment_type_enum, nullable=False),
        sa.Column("habit_log_id", sa.Uuid(), nullable=True),
        sa.Column("learning_id", sa.Uuid(), nullable=True),
        sa.Column("goal_id", sa.Uuid(), nullable=True),
        sa.Column("task_id", sa.Uuid(), nullable=True),
        sa.Column("snapshot_data", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["post_id"], ["posts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["habit_log_id"], ["habit_loggings.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["learning_id"], ["learnings.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["goal_id"], ["goals.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_post_attachments_id"), "post_attachments", ["id"], unique=False)
    op.create_index(
        op.f("ix_post_attachments_post_id"), "post_attachments", ["post_id"], unique=False
    )
    op.create_index(
        op.f("ix_post_attachments_attachment_type"),
        "post_attachments",
        ["attachment_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_post_attachments_habit_log_id"), "post_attachments", ["habit_log_id"], unique=False
    )
    op.create_index(
        op.f("ix_post_attachments_learning_id"), "post_attachments", ["learning_id"], unique=False
    )
    op.create_index(
        op.f("ix_post_attachments_goal_id"), "post_attachments", ["goal_id"], unique=False
    )
    op.create_index(
        op.f("ix_post_attachments_task_id"), "post_attachments", ["task_id"], unique=False
    )

    reaction_type_enum = postgresql.ENUM(
        "FIRE", "CLAP", "ROCKET", "INSPIRED", name="reactiontype", create_type=False
    )
    op.execute(
        "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'reactiontype') THEN "
        "CREATE TYPE reactiontype AS ENUM ('FIRE', 'CLAP', 'ROCKET', 'INSPIRED'); END IF; END $$;"
    )

    op.create_table(
        "post_reactions",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("reaction_type", reaction_type_enum, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["post_id"], ["posts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("post_id", "user_id", "reaction_type", name="post_user_reaction_uc"),
    )
    op.create_index(op.f("ix_post_reactions_id"), "post_reactions", ["id"], unique=False)
    op.create_index(op.f("ix_post_reactions_post_id"), "post_reactions", ["post_id"], unique=False)
    op.create_index(op.f("ix_post_reactions_user_id"), "post_reactions", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_table("post_reactions")
    op.drop_table("post_attachments")
    op.drop_table("posts")
    op.drop_table("learnings")
    op.execute("DROP TYPE IF EXISTS reactiontype")
    op.execute("DROP TYPE IF EXISTS attachmenttype")
