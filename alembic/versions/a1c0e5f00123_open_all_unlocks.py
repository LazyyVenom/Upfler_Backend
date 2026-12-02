"""open_all_unlocks

Revision ID: a1c0e5f00123
Revises: a1c0e5f00122
Create Date: 2026-12-02 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00123"
down_revision: str | Sequence[str] | None = "a1c0e5f00122"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("avatar_assets", "tier")
    op.drop_column("avatar_assets", "required_value")
    op.drop_column("pet_species", "unlock_level")
    op.drop_column("pet_species", "starter_available")
    op.add_column("pet_species", sa.Column("adopt_cost", sa.Integer(), nullable=True))
    op.execute(
        "UPDATE pet_species SET adopt_cost = CASE id "
        "WHEN 'owl' THEN 5 WHEN 'dragon' THEN 10 ELSE 3 END"
    )
    op.alter_column("pet_species", "adopt_cost", nullable=False)


def downgrade() -> None:
    op.drop_column("pet_species", "adopt_cost")
    op.add_column(
        "pet_species",
        sa.Column("starter_available", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column("pet_species", sa.Column("unlock_level", sa.Integer(), nullable=True))
    op.add_column(
        "avatar_assets",
        sa.Column("required_value", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "avatar_assets",
        sa.Column("tier", sa.String(length=20), server_default="FREE", nullable=False),
    )
