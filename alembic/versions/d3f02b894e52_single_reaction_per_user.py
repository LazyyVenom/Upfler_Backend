"""Enforce single reaction per user per post

Revision ID: d3f02b894e52
Revises: c2e91a783d41
Create Date: 2026-08-17 17:45:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "d3f02b894e52"
down_revision: str | Sequence[str] | None = "c2e91a783d41"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Deduplicate any existing multi-reactions keeping the latest one per (post_id, user_id)
    op.execute(
        """
        DELETE FROM post_reactions
        WHERE id NOT IN (
            SELECT DISTINCT ON (post_id, user_id) id
            FROM post_reactions
            ORDER BY post_id, user_id, created_at DESC
        );
        """
    )
    # 2. Drop old multi-reaction constraint
    op.drop_constraint("post_user_reaction_uc", "post_reactions", type_="unique")
    # 3. Add single reaction per user constraint
    op.create_unique_constraint("post_user_reaction_uc", "post_reactions", ["post_id", "user_id"])


def downgrade() -> None:
    op.drop_constraint("post_user_reaction_uc", "post_reactions", type_="unique")
    op.create_unique_constraint(
        "post_user_reaction_uc", "post_reactions", ["post_id", "user_id", "reaction_type"]
    )
