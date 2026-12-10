"""female_avatar_assets

Revision ID: a1c0e5f00130
Revises: a1c0e5f00129
Create Date: 2026-12-10 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00130"
down_revision: str | Sequence[str] | None = "a1c0e5f00129"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_AVATAR_ASSETS = (
    ("hairStyle", "long", "Long Straight"),
    ("hairStyle", "wavy", "Long Waves"),
    ("hairStyle", "ponytail", "Ponytail"),
    ("hairStyle", "bun", "Top Bun"),
    ("hairStyle", "bob", "Bob Cut"),
    ("hairStyle", "braids", "Twin Braids"),
    ("eyes", "lashes", "Lashed Eyes"),
    ("mouth", "lipstick", "Lipstick Smile"),
    ("headwear", "bow", "Hair Bow"),
    ("headwear", "flowerClip", "Flower Clip"),
)


def upgrade() -> None:
    bind = op.get_bind()
    for slot, slug, name in NEW_AVATAR_ASSETS:
        bind.execute(
            sa.text(
                "INSERT INTO avatar_assets "
                "(slot, slug, name, is_active) "
                "VALUES (:slot, :slug, :name, true) "
                "ON CONFLICT ON CONSTRAINT uq_avatar_asset_slot_slug DO NOTHING"
            ),
            {"slot": slot, "slug": slug, "name": name},
        )


def downgrade() -> None:
    bind = op.get_bind()
    for slot, slug, _ in NEW_AVATAR_ASSETS:
        bind.execute(
            sa.text("DELETE FROM avatar_assets WHERE slot = :slot AND slug = :slug"),
            {"slot": slot, "slug": slug},
        )
