"""apple_identity_tokens

Revision ID: a1c0e5f00136
Revises: a1c0e5f00135
Create Date: 2026-12-14 10:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00136"
down_revision: str | Sequence[str] | None = "a1c0e5f00135"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "apple_identity_tokens",
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("token_hash"),
    )
    op.create_index("ix_apple_identity_tokens_expires_at", "apple_identity_tokens", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_apple_identity_tokens_expires_at", table_name="apple_identity_tokens")
    op.drop_table("apple_identity_tokens")
