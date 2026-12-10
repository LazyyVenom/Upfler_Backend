from collections.abc import Iterable
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.users import User
from app.services.blocks import not_blocked_clause
from app.services.visibility import active_user_clause


def visible_handles(
    db: Session, handle_lists: Iterable[list[str] | None], viewer_id: UUID | None
) -> set[str]:
    handles = {handle for handles in handle_lists for handle in handles or ()}
    if not handles:
        return set()
    rows = db.query(User.username).filter(
        User.username.in_(handles),
        active_user_clause(),
        not_blocked_clause(viewer_id, User.id),
    )
    return {row.username for row in rows}


def shown_mentions(stored: list[str] | None, visible: set[str]) -> list[str]:
    return [handle for handle in stored or () if handle in visible]
