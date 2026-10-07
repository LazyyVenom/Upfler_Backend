"""reward_event_pet_id

Revision ID: a1c0e5f00110
Revises: a1c0e5f00109
Create Date: 2026-10-08 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00110"
down_revision: str | Sequence[str] | None = "a1c0e5f00109"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("reward_events", sa.Column("pet_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "reward_events_pet_id_fkey",
        "reward_events",
        "user_pets",
        ["pet_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("reward_events_pet_id_fkey", "reward_events", type_="foreignkey")
    op.drop_column("reward_events", "pet_id")
