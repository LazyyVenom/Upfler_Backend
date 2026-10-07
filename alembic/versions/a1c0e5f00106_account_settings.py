"""account_settings

Revision ID: a1c0e5f00106
Revises: a1c0e5f00101
Create Date: 2026-10-08 02:50:32.369986

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'a1c0e5f00106'
down_revision: str | Sequence[str] | None = 'a1c0e5f00101'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("accent_color", sa.String(length=16), nullable=True))
    op.add_column("users", sa.Column("theme", sa.String(length=8), nullable=True))
    op.execute(
        "DELETE FROM social_profiles a USING social_profiles b "
        "WHERE a.user_id = b.user_id AND a.platform = b.platform AND a.ctid < b.ctid"
    )
    op.create_unique_constraint(
        "social_profile_user_platform_uc", "social_profiles", ["user_id", "platform"]
    )
    op.drop_constraint("social_profiles_user_id_fkey", "social_profiles", type_="foreignkey")
    op.create_foreign_key(
        "social_profiles_user_id_fkey",
        "social_profiles",
        "users",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint("social_profiles_user_id_fkey", "social_profiles", type_="foreignkey")
    op.create_foreign_key(
        "social_profiles_user_id_fkey", "social_profiles", "users", ["user_id"], ["id"]
    )
    op.drop_constraint("social_profile_user_platform_uc", "social_profiles", type_="unique")
    op.drop_column("users", "theme")
    op.drop_column("users", "accent_color")
