"""strip_unavailable_learning_snapshots

Revision ID: a1c0e5f00137
Revises: a1c0e5f00136
Create Date: 2026-12-14 10:40:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "a1c0e5f00137"
down_revision: str | Sequence[str] | None = "a1c0e5f00136"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RANK = "CASE {} WHEN 'PUBLIC' THEN 2 WHEN 'FRIENDS' THEN 1 ELSE 0 END"


def upgrade() -> None:
    op.execute(
        "UPDATE post_attachments AS pa "
        "SET snapshot_data = "
        '\'{"title": null, "takeaway": null, "category": null, "unavailable": true}\'::jsonb '
        "FROM posts AS p "
        "WHERE p.id = pa.post_id AND pa.attachment_type = 'LEARNING' AND NOT EXISTS ("
        "SELECT 1 FROM learnings AS l WHERE l.id = pa.learning_id AND l.deleted_at IS NULL "
        f"AND {RANK.format('l.publishing_type')} >= {RANK.format('p.publishing_type')})"
    )


def downgrade() -> None:
    pass
