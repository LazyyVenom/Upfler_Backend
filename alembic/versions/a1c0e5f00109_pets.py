"""pets

Revision ID: a1c0e5f00109
Revises: a1c0e5f00103
Create Date: 2026-10-08 16:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00109"
down_revision: str | Sequence[str] | None = "a1c0e5f00103"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "pet_species",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=100), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("perk", sa.Text(), nullable=True),
        sa.Column("starter_available", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("unlock_card_id", sa.String(length=64), nullable=True),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.ForeignKeyConstraint(["unlock_card_id"], ["collectible_cards.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "user_pets",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("species_id", sa.String(length=32), nullable=False),
        sa.Column("nickname", sa.String(length=40), nullable=False),
        sa.Column("is_primary", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("level", sa.Integer(), server_default="1", nullable=False),
        sa.Column("xp", sa.Integer(), server_default="0", nullable=False),
        sa.Column("vitality", sa.Integer(), server_default="70", nullable=False),
        sa.Column("bond_points", sa.Integer(), server_default="0", nullable=False),
        sa.Column("wisdom_points", sa.Integer(), server_default="0", nullable=False),
        sa.Column("spirit_points", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_fed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_interacted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "unlocked_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("vitality BETWEEN 0 AND 100", name="user_pet_vitality_range"),
        sa.ForeignKeyConstraint(["species_id"], ["pet_species.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "species_id", name="user_pet_species_uc"),
    )
    op.create_index("ix_user_pets_user_id", "user_pets", ["user_id"])
    op.create_index(
        "ux_user_pets_one_primary",
        "user_pets",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("is_primary"),
    )
    op.create_table(
        "pet_daily_visits",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("visit_date", sa.Date(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "visit_date"),
    )


def downgrade() -> None:
    op.drop_table("pet_daily_visits")
    op.drop_index("ux_user_pets_one_primary", table_name="user_pets")
    op.drop_index("ix_user_pets_user_id", table_name="user_pets")
    op.drop_table("user_pets")
    op.drop_table("pet_species")
