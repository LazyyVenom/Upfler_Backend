"""gamification_fixes

Revision ID: a1c0e5f00112
Revises: a1c0e5f00110
Create Date: 2026-10-08 22:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00112"
down_revision: str | Sequence[str] | None = "a1c0e5f00110"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STARTER_PET_CARDS = ("pet_kitty", "pet_shiba", "pet_fox")
NEW_AVATAR_ASSETS = (
    ("headwearColor", "charcoal", "Charcoal", "FREE", 0, "headwearColor"),
    ("headwearColor", "emerald", "Emerald", "FREE", 0, "headwearColor"),
    ("glassesColor", "neonCyan", "Neon Cyan", "LEVEL", 3, "glassesColor"),
    ("glassesColor", "silver", "Silver", "FREE", 0, "glassesColor"),
    ("facialHair", "stubble", "Stubble", "FREE", 0, None),
)


def upgrade() -> None:
    op.create_index("ix_reward_events_pet_id", "reward_events", ["pet_id"])
    bind = op.get_bind()
    bind.execute(
        sa.text("UPDATE collectible_cards SET is_active = false WHERE id IN :ids").bindparams(
            sa.bindparam("ids", expanding=True)
        ),
        {"ids": list(STARTER_PET_CARDS)},
    )
    bind.execute(
        sa.text(
            "UPDATE avatar_assets SET is_active = false "
            "WHERE slot = 'glassesColor' AND slug = 'neon'"
        )
    )
    for slot, slug, name, tier, required_value, color_channel in NEW_AVATAR_ASSETS:
        bind.execute(
            sa.text(
                "INSERT INTO avatar_assets (slot, slug, name, tier, required_value, color_channel) "
                "VALUES (:slot, :slug, :name, :tier, :required_value, :color_channel) "
                "ON CONFLICT ON CONSTRAINT uq_avatar_asset_slot_slug DO NOTHING"
            ),
            {
                "slot": slot,
                "slug": slug,
                "name": name,
                "tier": tier,
                "required_value": required_value,
                "color_channel": color_channel,
            },
        )


def downgrade() -> None:
    bind = op.get_bind()
    for slot, slug, *_ in NEW_AVATAR_ASSETS:
        bind.execute(
            sa.text("DELETE FROM avatar_assets WHERE slot = :slot AND slug = :slug"),
            {"slot": slot, "slug": slug},
        )
    bind.execute(
        sa.text(
            "UPDATE avatar_assets SET is_active = true "
            "WHERE slot = 'glassesColor' AND slug = 'neon'"
        )
    )
    bind.execute(
        sa.text("UPDATE collectible_cards SET is_active = true WHERE id IN :ids").bindparams(
            sa.bindparam("ids", expanding=True)
        ),
        {"ids": list(STARTER_PET_CARDS)},
    )
    op.drop_index("ix_reward_events_pet_id", table_name="reward_events")
