"""drop_legacy_avatars

Revision ID: a1c0e5f00111
Revises: a1c0e5f00110
Create Date: 2026-10-08 20:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00111"
down_revision: str | Sequence[str] | None = "a1c0e5f00110"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("users_avatar_id_fkey", "users", type_="foreignkey")
    op.drop_column("users", "avatar_id")
    op.drop_table("avatars")


def downgrade() -> None:
    op.create_table(
        "avatars",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.add_column("users", sa.Column("avatar_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("users_avatar_id_fkey", "users", "avatars", ["avatar_id"], ["id"])
