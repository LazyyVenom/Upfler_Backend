"""add avatar_assets and user_avatars tables

Revision ID: e4a19c82f710
Revises: d3f02b894e52
Create Date: 2026-08-20 18:05:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "e4a19c82f710"
down_revision: str | Sequence[str] | None = "d3f02b894e52"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Create avatar_assets table
    op.create_table(
        "avatar_assets",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("slot", sa.String(length=32), nullable=False),
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column(
            "tier", sa.String(length=20), server_default="FREE", nullable=False
        ),
        sa.Column(
            "required_value", sa.Integer(), server_default="0", nullable=False
        ),
        sa.Column("color_channel", sa.String(length=32), nullable=True),
        sa.Column(
            "is_active", sa.Boolean(), server_default="true", nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=True,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slot", "slug", name="uq_avatar_asset_slot_slug"),
    )
    op.create_index(
        op.f("ix_avatar_assets_slot"), "avatar_assets", ["slot"], unique=False
    )
    op.create_index(
        op.f("ix_avatar_assets_slug"), "avatar_assets", ["slug"], unique=False
    )

    # 2. Create user_avatars table
    op.create_table(
        "user_avatars",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "loadout",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("svg_data", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=True,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )


def downgrade() -> None:
    op.drop_table("user_avatars")
    op.drop_index(op.f("ix_avatar_assets_slug"), table_name="avatar_assets")
    op.drop_index(op.f("ix_avatar_assets_slot"), table_name="avatar_assets")
    op.drop_table("avatar_assets")
