"""reward_event_revocation

Revision ID: a1c0e5f00133
Revises: a1c0e5f00132
Create Date: 2026-12-14 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00133"
down_revision: str | Sequence[str] | None = "a1c0e5f00132"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "reward_events", sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.drop_constraint("wallet_treats_non_negative", "user_wallets", type_="check")


def downgrade() -> None:
    op.execute("UPDATE user_wallets SET treats = 0 WHERE treats < 0")
    op.create_check_constraint("wallet_treats_non_negative", "user_wallets", "treats >= 0")
    op.execute("DELETE FROM reward_events WHERE revoked_at IS NOT NULL")
    op.drop_column("reward_events", "revoked_at")
