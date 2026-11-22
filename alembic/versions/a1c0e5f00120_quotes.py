"""quotes

Revision ID: a1c0e5f00120
Revises: a1c0e5f00119
Create Date: 2026-11-22 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00120"
down_revision: str | Sequence[str] | None = "a1c0e5f00119"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "quotes",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("text", sa.String(length=280), nullable=False),
        sa.Column("author", sa.String(length=100), nullable=True),
        sa.Column("category", sa.String(length=16), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("text", name="quote_text_uc"),
    )
    op.create_index("ix_quotes_category", "quotes", ["category"])
    op.create_table(
        "user_daily_quotes",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("quote_date", sa.Date(), nullable=False),
        sa.Column("quote_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["quote_id"], ["quotes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "quote_date"),
    )


def downgrade() -> None:
    op.drop_table("user_daily_quotes")
    op.drop_index("ix_quotes_category", table_name="quotes")
    op.drop_table("quotes")
