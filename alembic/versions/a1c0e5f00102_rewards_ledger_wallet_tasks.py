"""rewards ledger wallet tasks

Revision ID: a1c0e5f00102
Revises: a1c0e5f00107
Create Date: 2026-10-08 13:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00102"
down_revision: str | Sequence[str] | None = "a1c0e5f00107"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "reward_events",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("source_id", sa.Text(), nullable=False),
        sa.Column("xp", sa.Integer(), server_default="0", nullable=False),
        sa.Column("treats", sa.Integer(), server_default="0", nullable=False),
        sa.Column("pet_xp", sa.Integer(), server_default="0", nullable=False),
        sa.Column("chest_tier", sa.String(length=16), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "source_type", "source_id", name="reward_event_source_uc"),
    )
    op.create_index("ix_reward_events_user_created", "reward_events", ["user_id", "created_at"])
    op.create_table(
        "user_wallets",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("treats", sa.Integer(), server_default="0", nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
        sa.CheckConstraint("treats >= 0", name="wallet_treats_non_negative"),
    )
    op.add_column("tasks", sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_tasks_completed_at", "tasks", ["completed_at"])
    op.execute("UPDATE tasks SET completed_at = created_at WHERE completed IS TRUE")


def downgrade() -> None:
    op.drop_index("ix_tasks_completed_at", table_name="tasks")
    op.drop_column("tasks", "completed_at")
    op.drop_table("user_wallets")
    op.drop_index("ix_reward_events_user_created", table_name="reward_events")
    op.drop_table("reward_events")
