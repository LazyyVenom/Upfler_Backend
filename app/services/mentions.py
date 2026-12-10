from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import exists
from sqlalchemy.orm import Session

from app.models.notifications import NotificationType
from app.models.posts import Post
from app.models.users import User
from app.services.blocks import not_blocked_clause
from app.services.notifications import notify
from app.services.post_visibility import visible_post_clause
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


SNIPPET_LENGTH = 120


def snippet(text: str | None) -> str:
    return (text or "")[:SNIPPET_LENGTH]


def resolve_mentions(db: Session, handles: list[str]) -> list[User]:
    if not handles:
        return []
    found = {
        user.username: user
        for user in db.query(User).filter(User.username.in_(handles), active_user_clause())
    }
    return [found[handle] for handle in handles if handle in found]


def notify_mentions(
    db: Session,
    *,
    post: Post,
    actor: User,
    users: list[User],
    comment_id: UUID | None,
    text: str,
) -> None:
    for user in users:
        if user.id == actor.id or (comment_id is not None and user.id == post.user_id):
            continue
        can_view = db.query(
            exists().where(Post.id == post.id, visible_post_clause(user.id))
        ).scalar()
        if not can_view:
            continue
        notify(
            db,
            user.id,
            NotificationType.MENTION,
            actor_id=actor.id,
            entity_id=comment_id or post.id,
            payload={
                "post_id": str(post.id),
                "comment_id": str(comment_id) if comment_id else None,
                "snippet": snippet(text),
            },
            refresh=True,
        )
