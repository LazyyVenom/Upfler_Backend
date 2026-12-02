"""remove_treasure

Revision ID: a1c0e5f00122
Revises: a1c0e5f00121
Create Date: 2026-12-02 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "a1c0e5f00122"
down_revision: str | Sequence[str] | None = "a1c0e5f00121"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

GATED_ASSETS = (
    ("headwear", "headphones", "LEVEL", 5),
    ("glasses", "vrVisor", "LEVEL", 8),
    ("headwear", "bandana", "STREAK", 7),
    ("aura", "sparkles", "STREAK", 14),
    ("headwearColor", "gold", "PREMIUM", 0),
)


def upgrade() -> None:
    op.execute("ALTER TABLE pet_species DROP CONSTRAINT IF EXISTS pet_species_unlock_card_id_fkey")
    op.drop_column("pet_species", "unlock_card_id")
    op.add_column("pet_species", sa.Column("unlock_level", sa.Integer(), nullable=True))
    op.execute("UPDATE pet_species SET unlock_level = 5 WHERE id = 'owl'")
    op.execute("UPDATE pet_species SET unlock_level = 10 WHERE id = 'dragon'")

    op.drop_column("reward_events", "chest_tier")
    op.execute("DELETE FROM reward_events WHERE source_type = 'STARTER_PACK'")

    op.drop_table("daily_chest_claims")
    op.drop_index("ix_chest_openings_user_id", table_name="chest_openings")
    op.drop_table("chest_openings")
    op.drop_table("user_cards")
    op.drop_table("user_chests")
    op.drop_index("ix_collectible_cards_category", table_name="collectible_cards")
    op.drop_table("collectible_cards")

    bind = op.get_bind()
    keep = " OR ".join(f"(slot = :slot{i} AND slug = :slug{i})" for i in range(len(GATED_ASSETS)))
    params = {}
    for i, (slot, slug, _, _) in enumerate(GATED_ASSETS):
        params[f"slot{i}"] = slot
        params[f"slug{i}"] = slug
    bind.execute(
        sa.text(
            "UPDATE avatar_assets SET tier = 'FREE', required_value = 0 "
            f"WHERE tier IN ('CARD', 'LEVEL', 'STREAK') AND NOT ({keep})"
        ),
        params,
    )
    for slot, slug, tier, required_value in GATED_ASSETS:
        bind.execute(
            sa.text(
                "UPDATE avatar_assets SET tier = :tier, required_value = :required_value "
                "WHERE slot = :slot AND slug = :slug"
            ),
            {"slot": slot, "slug": slug, "tier": tier, "required_value": required_value},
        )


def downgrade() -> None:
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

    op.add_column("reward_events", sa.Column("chest_tier", sa.String(length=16), nullable=True))

    op.drop_column("pet_species", "unlock_level")
    op.add_column("pet_species", sa.Column("unlock_card_id", sa.String(length=64), nullable=True))
    op.create_foreign_key(
        "pet_species_unlock_card_id_fkey",
        "pet_species",
        "collectible_cards",
        ["unlock_card_id"],
        ["id"],
    )
