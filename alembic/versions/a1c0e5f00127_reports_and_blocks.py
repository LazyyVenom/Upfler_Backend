"""reports and blocks

Revision ID: a1c0e5f00127
Revises: a1c0e5f00126
Create Date: 2026-12-05 16:10:05.489137

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00127"
down_revision: str | Sequence[str] | None = "a1c0e5f00126"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TARGET_TYPE = sa.Enum("POST", "USER", name="reporttargettype")
REASON = sa.Enum(
    "SPAM",
    "HARASSMENT",
    "HATE",
    "SEXUAL",
    "VIOLENCE",
    "SELF_HARM",
    "OTHER",
    name="reportreason",
)
STATUS = sa.Enum("OPEN", "REMOVED", "DISMISSED", name="reportstatus")


def upgrade() -> None:
    op.add_column("posts", sa.Column("hidden_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "reports",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("reporter_id", sa.Uuid(), nullable=False),
        sa.Column("target_type", TARGET_TYPE, nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("reason", REASON, nullable=False),
        sa.Column("details", sa.Text(), nullable=True),
        sa.Column("status", STATUS, server_default="OPEN", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(["reporter_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["resolved_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("reporter_id", "target_type", "target_id", name="report_target_uc"),
    )
    op.create_index(op.f("ix_reports_reporter_id"), "reports", ["reporter_id"], unique=False)
    op.create_index("ix_reports_target", "reports", ["target_type", "target_id"], unique=False)
    op.create_index("ix_reports_status_created", "reports", ["status", "created_at"], unique=False)

    op.create_table(
        "blocks",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("blocker_id", sa.Uuid(), nullable=False),
        sa.Column("blocked_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("blocker_id <> blocked_id", name="block_not_self"),
        sa.ForeignKeyConstraint(["blocked_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["blocker_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("blocker_id", "blocked_id", name="block_pair_uc"),
    )
    op.create_index(op.f("ix_blocks_blocker_id"), "blocks", ["blocker_id"], unique=False)
    op.create_index(op.f("ix_blocks_blocked_id"), "blocks", ["blocked_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_blocks_blocked_id"), table_name="blocks")
    op.drop_index(op.f("ix_blocks_blocker_id"), table_name="blocks")
    op.drop_table("blocks")
    op.drop_index("ix_reports_status_created", table_name="reports")
    op.drop_index("ix_reports_target", table_name="reports")
    op.drop_index(op.f("ix_reports_reporter_id"), table_name="reports")
    op.drop_table("reports")
    bind = op.get_bind()
    for enum_type in (STATUS, REASON, TARGET_TYPE):
        enum_type.drop(bind, checkfirst=True)
    op.drop_column("posts", "hidden_at")
