"""treasure cards chests

Revision ID: a1c0e5f00103
Revises: a1c0e5f00104
Create Date: 2026-10-08 14:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "a1c0e5f00103"
down_revision: str | Sequence[str] | None = "a1c0e5f00104"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "collectible_cards",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("category", sa.String(length=8), nullable=False),
        sa.Column("slot", sa.String(length=32), nullable=True),
        sa.Column("target_value", sa.String(length=64), nullable=True),
        sa.Column("required_count", sa.Integer(), server_default="4", nullable=False),
        sa.Column("drop_weight", sa.Integer(), server_default="100", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_collectible_cards_category", "collectible_cards", ["category"])
    op.create_table(
        "user_chests",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("tier", sa.String(length=16), nullable=False),
        sa.Column("count", sa.Integer(), server_default="0", nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "tier"),
        sa.CheckConstraint("count >= 0", name="user_chests_count_non_negative"),
    )
    op.create_table(
        "user_cards",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("card_id", sa.String(length=64), nullable=False),
        sa.Column("count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("unlocked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["card_id"], ["collectible_cards.id"]),
        sa.PrimaryKeyConstraint("user_id", "card_id"),
    )
    op.create_table(
        "chest_openings",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("tier", sa.String(length=16), nullable=False),
        sa.Column("drops", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "opened_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_chest_openings_user_id", "chest_openings", ["user_id"])
    op.create_table(
        "daily_chest_claims",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("claim_date", sa.Date(), nullable=False),
        sa.Column("tier", sa.String(length=16), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "claim_date"),
    )


def downgrade() -> None:
    op.drop_table("daily_chest_claims")
    op.drop_index("ix_chest_openings_user_id", table_name="chest_openings")
    op.drop_table("chest_openings")
    op.drop_table("user_cards")
    op.drop_table("user_chests")
    op.drop_index("ix_collectible_cards_category", table_name="collectible_cards")
    op.drop_table("collectible_cards")
