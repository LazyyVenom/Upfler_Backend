"""apple_sign_in

Revision ID: a1c0e5f00126
Revises: a1c0e5f00125
Create Date: 2026-12-05 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00126"
down_revision: str | Sequence[str] | None = "a1c0e5f00125"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("apple_sub", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("apple_refresh_token", sa.Text(), nullable=True))
    op.create_unique_constraint("users_apple_sub_key", "users", ["apple_sub"])


def downgrade() -> None:
    op.drop_constraint("users_apple_sub_key", "users", type_="unique")
    op.drop_column("users", "apple_refresh_token")
    op.drop_column("users", "apple_sub")
