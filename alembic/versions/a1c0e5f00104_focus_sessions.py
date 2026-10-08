"""focus sessions

Revision ID: a1c0e5f00104
Revises: a1c0e5f00108
Create Date: 2026-10-08 14:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00104"
down_revision: str | Sequence[str] | None = "a1c0e5f00108"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "focus_sessions",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("template_id", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("mode", sa.String(length=16), nullable=False),
        sa.Column("planned_seconds", sa.Integer(), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed", sa.Boolean(), nullable=False),
        sa.Column("habit_log_id", sa.Uuid(), nullable=True),
        sa.Column("logged_value", sa.Float(), nullable=True),
        sa.Column("client_session_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "duration_seconds >= 0 AND duration_seconds <= 86400", name="focus_duration_range"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["template_id"], ["habit_templates.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["habit_log_id"], ["habit_loggings.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "client_session_id", name="focus_client_session_uc"),
    )
    op.create_index("ix_focus_sessions_user_ended", "focus_sessions", ["user_id", "ended_at"])
    op.create_table(
        "user_focus_settings",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("focus_minutes", sa.Integer(), server_default="25", nullable=False),
        sa.Column("short_break_minutes", sa.Integer(), server_default="5", nullable=False),
        sa.Column("long_break_minutes", sa.Integer(), server_default="15", nullable=False),
        sa.Column("long_break_interval", sa.Integer(), server_default="4", nullable=False),
        sa.Column("auto_log", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("default_template_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["default_template_id"], ["habit_templates.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("user_id"),
    )


def downgrade() -> None:
    op.drop_table("user_focus_settings")
    op.drop_index("ix_focus_sessions_user_ended", table_name="focus_sessions")
    op.drop_table("focus_sessions")
