"""habit_periods_and_log_requests

Revision ID: a1c0e5f00113
Revises: a1c0e5f00111
Create Date: 2026-10-08 22:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00113"
down_revision: str | Sequence[str] | None = "a1c0e5f00111"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("UPDATE tasks SET completed = false WHERE completed IS NULL")
    op.alter_column(
        "tasks",
        "completed",
        existing_type=sa.Boolean(),
        nullable=False,
        server_default=sa.text("false"),
    )

    op.create_table(
        "habit_log_requests",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("client_request_id", sa.Uuid(), nullable=False),
        sa.Column("log_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=True,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["log_id"], ["habit_loggings.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "client_request_id"),
    )
    op.create_index(
        "ix_habit_log_requests_log_id", "habit_log_requests", ["log_id"], unique=False
    )

    op.execute(
        """
        WITH periods AS (
            SELECT
                hl.id,
                uh.target_value,
                SUM(hl.value) OVER (
                    PARTITION BY
                        hl.user_id,
                        hl.template_id,
                        date_trunc(
                            CASE WHEN uh.target_type = 'WEEKLY' THEN 'week' ELSE 'month' END,
                            hl.date
                        )
                ) AS total
            FROM habit_loggings hl
            JOIN user_habits uh
                ON uh.user_id = hl.user_id AND uh.template_id = hl.template_id
            WHERE uh.target_type IN ('WEEKLY', 'MONTHLY')
        )
        UPDATE habit_loggings hl
        SET status = CASE
            WHEN periods.target_value > 0 AND periods.total >= periods.target_value
                THEN 'COMPLETE'::status
            ELSE 'INCOMPLETE'::status
        END
        FROM periods
        WHERE periods.id = hl.id
        """
    )


def downgrade() -> None:
    op.drop_index("ix_habit_log_requests_log_id", table_name="habit_log_requests")
    op.drop_table("habit_log_requests")
    op.alter_column(
        "tasks",
        "completed",
        existing_type=sa.Boolean(),
        nullable=True,
        server_default=None,
    )
