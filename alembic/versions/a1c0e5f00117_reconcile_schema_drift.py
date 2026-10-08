"""reconcile_schema_drift

Revision ID: a1c0e5f00117
Revises: a1c0e5f00116
Create Date: 2026-10-09 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00117"
down_revision: str | Sequence[str] | None = "a1c0e5f00116"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SERVER_DEFAULTS = (
    ("avatar_assets", "tier", "'FREE'"),
    ("avatar_assets", "required_value", "0"),
    ("avatar_assets", "is_active", "true"),
    ("posts", "publishing_type", "'PUBLIC'"),
    ("user_avatars", "version", "1"),
)


def upgrade() -> None:
    for table, column, default in SERVER_DEFAULTS:
        op.execute(f"ALTER TABLE {table} ALTER COLUMN {column} SET DEFAULT {default}")

    op.execute(
        "UPDATE learnings SET updated_at = coalesce(created_at, now()) WHERE updated_at IS NULL"
    )
    op.execute("ALTER TABLE learnings ALTER COLUMN updated_at SET NOT NULL")

    pk_name = sa.inspect(op.get_bind()).get_pk_constraint("user_interests").get("name")
    if pk_name is None:
        op.create_primary_key("user_category_uc", "user_interests", ["user_id", "category_id"])
    elif pk_name != "user_category_uc":
        op.execute(f'ALTER TABLE user_interests RENAME CONSTRAINT "{pk_name}" TO user_category_uc')


def downgrade() -> None:
    pass
