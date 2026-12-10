"""post comments and mentions

Revision ID: a1c0e5f00129
Revises: a1c0e5f00128
Create Date: 2026-12-10 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "a1c0e5f00129"
down_revision: str | Sequence[str] | None = "a1c0e5f00128"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _mentions_column() -> sa.Column:
    return sa.Column("mentions", postgresql.ARRAY(sa.Text()), server_default="{}", nullable=False)


def upgrade() -> None:
    op.execute("ALTER TYPE reporttargettype ADD VALUE IF NOT EXISTS 'COMMENT'")
    op.add_column("posts", _mentions_column())
    op.create_table(
        "post_comments",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        _mentions_column(),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("hidden_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["post_id"], ["posts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_post_comments_post_created", "post_comments", ["post_id", "created_at"], unique=False
    )
    op.create_index(op.f("ix_post_comments_user_id"), "post_comments", ["user_id"], unique=False)
    op.create_index(
        "ix_notifications_mention_entity",
        "notifications",
        ["entity_key"],
        unique=False,
        postgresql_where=sa.text("type = 'MENTION'"),
    )


def downgrade() -> None:
    op.drop_index(
        "ix_notifications_mention_entity",
        table_name="notifications",
        postgresql_where=sa.text("type = 'MENTION'"),
    )
    op.execute("DELETE FROM notifications WHERE type IN ('COMMENT', 'MENTION')")
    op.drop_index(op.f("ix_post_comments_user_id"), table_name="post_comments")
    op.drop_index("ix_post_comments_post_created", table_name="post_comments")
    op.drop_table("post_comments")
    op.drop_column("posts", "mentions")
    op.execute("DELETE FROM reports WHERE target_type = 'COMMENT'")
    op.execute("ALTER TYPE reporttargettype RENAME TO reporttargettype_old")
    op.execute("CREATE TYPE reporttargettype AS ENUM ('POST', 'USER')")
    op.execute(
        "ALTER TABLE reports ALTER COLUMN target_type TYPE reporttargettype "
        "USING target_type::text::reporttargettype"
    )
    op.execute("DROP TYPE reporttargettype_old")
