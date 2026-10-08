"""progress trackers

Revision ID: a1c0e5f00105
Revises: a1c0e5f00106
Create Date: 2026-10-08 12:05:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00105"
down_revision: str | Sequence[str] | None = "a1c0e5f00106"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "tracker_units",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("label", sa.String(length=40), nullable=False),
        sa.Column("value", sa.String(length=16), nullable=False),
        sa.Column("position", sa.String(length=8), server_default="suffix", nullable=False),
        sa.Column("category", sa.String(length=32), server_default="custom", nullable=False),
        sa.Column("is_system", sa.Boolean(), server_default="false", nullable=False),
        sa.CheckConstraint("position IN ('prefix', 'suffix')", name="tracker_unit_position"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_tracker_units_user_id"), "tracker_units", ["user_id"], unique=False)
    op.create_table(
        "progress_trackers",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("current_value", sa.Float(), server_default="0", nullable=False),
        sa.Column("target_value", sa.Float(), nullable=False),
        sa.Column("unit_label", sa.String(length=16), nullable=True),
        sa.Column("unit_position", sa.String(length=8), server_default="suffix", nullable=False),
        sa.Column("step", sa.Float(), server_default="1", nullable=False),
        sa.Column("color_theme", sa.String(length=24), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True
        ),
        sa.CheckConstraint("target_value > 0", name="tracker_target_positive"),
        sa.CheckConstraint("step > 0", name="tracker_step_positive"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_progress_trackers_user_id"), "progress_trackers", ["user_id"], unique=False
    )
    op.create_table(
        "progress_tracker_entries",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tracker_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tracker_id"], ["progress_trackers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_progress_tracker_entries_tracker_id"),
        "progress_tracker_entries",
        ["tracker_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_progress_tracker_entries_tracker_id"), table_name="progress_tracker_entries"
    )
    op.drop_table("progress_tracker_entries")
    op.drop_index(op.f("ix_progress_trackers_user_id"), table_name="progress_trackers")
    op.drop_table("progress_trackers")
    op.drop_index(op.f("ix_tracker_units_user_id"), table_name="tracker_units")
    op.drop_table("tracker_units")
