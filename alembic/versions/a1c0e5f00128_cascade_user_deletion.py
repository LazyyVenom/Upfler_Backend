"""cascade user deletion

Revision ID: a1c0e5f00128
Revises: a1c0e5f00127
Create Date: 2026-12-05 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00128"
down_revision: str | Sequence[str] | None = "a1c0e5f00127"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

USER_FKS = (
    ("follows", "follower_id"),
    ("follows", "following_id"),
    ("goals", "user_id"),
    ("tasks", "user_id"),
    ("user_interests", "user_id"),
    ("user_habits", "user_id"),
    ("habit_loggings", "user_id"),
)


def _repoint(table: str, column: str, ondelete: str | None) -> None:
    name = f"{table}_{column}_fkey"
    op.drop_constraint(name, table, type_="foreignkey")
    op.create_foreign_key(name, table, "users", [column], ["id"], ondelete=ondelete)


def upgrade() -> None:
    for table, column in USER_FKS:
        _repoint(table, column, "CASCADE")
    op.alter_column("habit_templates", "creator_id", existing_type=sa.Uuid(), nullable=True)
    _repoint("habit_templates", "creator_id", "SET NULL")


def downgrade() -> None:
    _repoint("habit_templates", "creator_id", None)
    for table, column in USER_FKS:
        _repoint(table, column, None)
