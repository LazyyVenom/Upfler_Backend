"""Fix frozen timestamp server defaults

Revision ID: b1f4c7a92e30
Revises: 03e56fc984ec
Create Date: 2026-08-15 19:40:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b1f4c7a92e30"
down_revision: Union[str, Sequence[str], None] = "03e56fc984ec"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = [
    ("users", "created_at"),
    ("users", "updated_at"),
    ("goals", "created_at"),
    ("habit_loggings", "logged_at"),
    ("user_habits", "created_at"),
    ("follows", "created_at"),
]


def upgrade() -> None:
    for table, column in COLUMNS:
        op.alter_column(
            table,
            column,
            server_default=sa.text("now()"),
            existing_type=sa.DateTime(timezone=True),
        )


def downgrade() -> None:
    for table, column in COLUMNS:
        op.alter_column(
            table,
            column,
            server_default=None,
            existing_type=sa.DateTime(timezone=True),
        )
