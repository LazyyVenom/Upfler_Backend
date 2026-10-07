"""core logs streaks timezone

Revision ID: a1c0e5f00101
Revises: e4a19c82f710
Create Date: 2026-10-08 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00101"
down_revision: str | Sequence[str] | None = "e4a19c82f710"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("timezone", sa.Text(), server_default="UTC", nullable=False))
    op.add_column("user_habits", sa.Column("last_completed_period", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("user_habits", "last_completed_period")
    op.drop_column("users", "timezone")
