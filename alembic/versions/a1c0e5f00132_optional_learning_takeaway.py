"""optional_learning_takeaway

Revision ID: a1c0e5f00132
Revises: a1c0e5f00131
Create Date: 2026-12-11 22:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00132"
down_revision: str | Sequence[str] | None = "a1c0e5f00131"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("learnings", "takeaway", existing_type=sa.Text(), nullable=True)
    op.execute("UPDATE learnings SET takeaway = NULL WHERE btrim(takeaway) = ''")
    op.execute("UPDATE learnings SET category = NULL WHERE btrim(category) = ''")
    op.execute("UPDATE learnings SET category = btrim(category) WHERE category <> btrim(category)")


def downgrade() -> None:
    op.execute("UPDATE learnings SET takeaway = '' WHERE takeaway IS NULL")
    op.alter_column("learnings", "takeaway", existing_type=sa.Text(), nullable=False)
