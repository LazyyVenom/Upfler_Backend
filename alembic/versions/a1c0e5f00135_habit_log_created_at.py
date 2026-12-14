"""habit_log_created_at

Revision ID: a1c0e5f00135
Revises: a1c0e5f00134
Create Date: 2026-12-14 10:20:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00135"
down_revision: str | Sequence[str] | None = "a1c0e5f00134"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "habit_loggings",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.execute("UPDATE habit_loggings SET created_at = logged_at WHERE logged_at IS NOT NULL")


def downgrade() -> None:
    op.drop_column("habit_loggings", "created_at")
