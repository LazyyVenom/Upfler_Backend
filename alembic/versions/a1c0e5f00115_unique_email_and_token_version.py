"""unique_email_and_token_version

Revision ID: a1c0e5f00115
Revises: a1c0e5f00111
Create Date: 2026-10-08 20:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00115"
down_revision: str | Sequence[str] | None = "a1c0e5f00111"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    duplicates = (
        op.get_bind()
        .execute(
            sa.text(
                "SELECT lower(email) AS email, count(*) AS n FROM users "
                "WHERE account_status <> 'DELETED' "
                "GROUP BY lower(email) HAVING count(*) > 1 ORDER BY 1"
            )
        )
        .all()
    )
    if duplicates:
        listing = ", ".join(f"{row.email} ({row.n})" for row in duplicates)
        raise RuntimeError(
            "Cannot add unique index on lower(users.email): resolve duplicate "
            f"non-deleted accounts first: {listing}"
        )

    op.add_column(
        "users",
        sa.Column("token_version", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_index(
        "uq_users_email_lower_active",
        "users",
        [sa.text("lower(email)")],
        unique=True,
        postgresql_where=sa.text("account_status <> 'DELETED'"),
    )


def downgrade() -> None:
    op.drop_index("uq_users_email_lower_active", table_name="users")
    op.drop_column("users", "token_version")
