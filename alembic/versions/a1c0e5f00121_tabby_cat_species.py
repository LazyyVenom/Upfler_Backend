"""tabby_cat_species

Revision ID: a1c0e5f00121
Revises: a1c0e5f00120
Create Date: 2026-11-22 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00121"
down_revision: str | Sequence[str] | None = "a1c0e5f00120"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("UPDATE pet_species SET sort_order = 5 WHERE id = 'dragon'"))
    bind.execute(sa.text("UPDATE pet_species SET sort_order = 4 WHERE id = 'owl'"))
    bind.execute(
        sa.text(
            "INSERT INTO pet_species "
            "(id, name, title, description, perk, starter_available, sort_order) "
            "VALUES (:id, :name, :title, :description, :perk, true, 3) "
            "ON CONFLICT (id) DO NOTHING"
        ),
        {
            "id": "tabby",
            "name": "Tabby Cat",
            "title": "The Cozy Hunter",
            "description": (
                "A warm orange tabby who curls up beside you while you focus "
                "and pounces on every finished session."
            ),
            "perk": "+1 treat per focus session",
        },
    )


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(
        sa.text(
            "DELETE FROM pet_species WHERE id = 'tabby' "
            "AND NOT EXISTS (SELECT 1 FROM user_pets WHERE species_id = 'tabby')"
        )
    )
    bind.execute(sa.text("UPDATE pet_species SET sort_order = 3 WHERE id = 'owl'"))
    bind.execute(sa.text("UPDATE pet_species SET sort_order = 4 WHERE id = 'dragon'"))
