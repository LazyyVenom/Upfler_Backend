"""unverified_email_release

Revision ID: a1c0e5f00134
Revises: a1c0e5f00133
Create Date: 2026-12-14 10:10:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00134"
down_revision: str | Sequence[str] | None = "a1c0e5f00133"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("users", "email", existing_type=sa.Text(), nullable=True)
    op.drop_index("uq_users_email_lower_active", table_name="users")
    op.create_index(
        "uq_users_verified_email_lower",
        "users",
        [sa.text("lower(email)")],
        unique=True,
        postgresql_where=sa.text("account_status <> 'DELETED' AND email_verified IS TRUE"),
    )


def downgrade() -> None:
    op.drop_index("uq_users_verified_email_lower", table_name="users")
    op.execute("UPDATE users SET email = 'released+' || id || '@invalid' WHERE email IS NULL")
    op.execute(
        "UPDATE users SET email = 'released+' || id || '@invalid' WHERE id IN ("
        "SELECT id FROM (SELECT id, row_number() OVER ("
        "PARTITION BY lower(email) ORDER BY email_verified IS TRUE DESC, created_at, id"
        ") AS position FROM users WHERE account_status <> 'DELETED') ranked "
        "WHERE position > 1)"
    )
    op.create_index(
        "uq_users_email_lower_active",
        "users",
        [sa.text("lower(email)")],
        unique=True,
        postgresql_where=sa.text("account_status <> 'DELETED'"),
    )
    op.alter_column("users", "email", existing_type=sa.Text(), nullable=False)
