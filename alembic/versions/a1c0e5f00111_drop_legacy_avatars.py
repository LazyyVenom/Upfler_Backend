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
    inspector = sa.inspect(op.get_bind())
    for fk in inspector.get_foreign_keys("users"):
        if "avatar_id" in fk["constrained_columns"] and fk.get("name"):
            op.drop_constraint(fk["name"], "users", type_="foreignkey")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS avatar_id")
    op.execute("DROP TABLE IF EXISTS avatars")


def downgrade() -> None:
    op.create_table(
        "avatars",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.add_column("users", sa.Column("avatar_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("users_avatar_id_fkey", "users", "avatars", ["avatar_id"], ["id"])
