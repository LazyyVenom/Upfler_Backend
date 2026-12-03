"""refresh_token_parent_family

Revision ID: a1c0e5f00125
Revises: a1c0e5f00124
Create Date: 2026-12-04 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00125"
down_revision: str | Sequence[str] | None = "a1c0e5f00124"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("refresh_tokens", sa.Column("parent_family_id", sa.Uuid(), nullable=True))
    op.create_index(
        "ix_refresh_tokens_family_active",
        "refresh_tokens",
        ["family_id"],
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.create_index(
        "ix_refresh_tokens_parent_family_id",
        "refresh_tokens",
        ["parent_family_id"],
        postgresql_where=sa.text("parent_family_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_refresh_tokens_parent_family_id", table_name="refresh_tokens")
    op.drop_index("ix_refresh_tokens_family_active", table_name="refresh_tokens")
    op.drop_column("refresh_tokens", "parent_family_id")
