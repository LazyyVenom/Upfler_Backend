"""finite_values_and_token_cleanup

Revision ID: a1c0e5f00116
Revises: a1c0e5f00112
Create Date: 2026-10-08 23:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00116"
down_revision: str | Sequence[str] | None = "a1c0e5f00112"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NON_FINITE = "NOT (abs({column}) < 'Infinity'::float8)"

SANITIZE = (
    ("user_habits", "target_value", "CASE WHEN target_value = 'Infinity' THEN 1e9 ELSE 1 END"),
    ("habit_loggings", "value", "CASE WHEN value = 'Infinity' THEN 1e9 ELSE 0 END"),
    ("progress_tracker_entries", "amount", "0"),
    ("progress_trackers", "current_value", "0"),
    (
        "progress_trackers",
        "target_value",
        "CASE WHEN target_value = 'Infinity' THEN 1e12 ELSE 1 END",
    ),
    ("progress_trackers", "step", "1"),
    ("focus_sessions", "logged_value", "NULL"),
)

CHECKS = (
    ("user_habits", "target_value", "user_habit_target_finite"),
    ("habit_loggings", "value", "habit_log_value_finite"),
    ("progress_tracker_entries", "amount", "tracker_entry_amount_finite"),
    ("progress_trackers", "current_value", "tracker_current_finite"),
    ("progress_trackers", "target_value", "tracker_target_finite"),
    ("progress_trackers", "step", "tracker_step_finite"),
    ("focus_sessions", "logged_value", "focus_logged_value_finite"),
)


def upgrade() -> None:
    for table, column, replacement in SANITIZE:
        op.execute(
            f"UPDATE {table} SET {column} = {replacement} "
            f"WHERE {NON_FINITE.format(column=column)}"
        )
    for table, column, name in CHECKS:
        op.create_check_constraint(name, table, f"abs({column}) < 'Infinity'::float8")
    op.drop_column("users", "email_verification_token")
    op.drop_column("users", "password_reset_token")


def downgrade() -> None:
    op.add_column("users", sa.Column("password_reset_token", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("email_verification_token", sa.Text(), nullable=True))
    for table, _, name in reversed(CHECKS):
        op.drop_constraint(name, table, type_="check")
