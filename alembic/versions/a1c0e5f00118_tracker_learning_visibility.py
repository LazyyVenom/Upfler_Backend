"""tracker_learning_visibility

Revision ID: a1c0e5f00118
Revises: a1c0e5f00117
Create Date: 2026-11-04 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "a1c0e5f00118"
down_revision: str | Sequence[str] | None = "a1c0e5f00117"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("progress_trackers", "learnings")


def _publishing_type() -> postgresql.ENUM:
    return postgresql.ENUM("PRIVATE", "PUBLIC", "FRIENDS", name="publishingtype", create_type=False)


def upgrade() -> None:
    for table in TABLES:
        op.add_column(
            table,
            sa.Column(
                "publishing_type",
                _publishing_type(),
                server_default="PRIVATE",
                nullable=False,
            ),
        )


def downgrade() -> None:
    for table in TABLES:
        op.drop_column(table, "publishing_type")
