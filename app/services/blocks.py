from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import and_, exists, func, or_, true
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.observability import observability
from app.models.avatars import UserAvatar
from app.models.follows import Follow
from app.models.moderation import Block
from app.models.users import User
from app.services.visibility import active_user_clause


def blocked_pair_clause(viewer_id: UUID, other_id):
    return exists().where(
        or_(
            and_(Block.blocker_id == viewer_id, Block.blocked_id == other_id),
            and_(Block.blocker_id == other_id, Block.blocked_id == viewer_id),
        )
    )


def not_blocked_clause(viewer_id: UUID | None, other_id):
    if viewer_id is None:
        return true()
    return ~blocked_pair_clause(viewer_id, other_id)


def is_blocked_between(db: Session, viewer_id: UUID | None, other_id: UUID) -> bool:
    if viewer_id is None or viewer_id == other_id:
        return False
    return db.query(blocked_pair_clause(viewer_id, other_id)).scalar()


def _target(db: Session, username: str) -> User:
    target = db.query(User).filter(User.username == username).first()
    if not target:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    return target


def block_user(db: Session, blocker: User, username: str) -> None:
    target = _target(db, username)
    if target.id == blocker.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You can't block yourself")
    created = db.execute(
        insert(Block)
        .values(blocker_id=blocker.id, blocked_id=target.id)
        .on_conflict_do_nothing(constraint="block_pair_uc")
    ).rowcount
    unfollowed = (
        db.query(Follow)
        .filter(
            or_(
                and_(Follow.follower_id == blocker.id, Follow.following_id == target.id),
                and_(Follow.follower_id == target.id, Follow.following_id == blocker.id),
            )
        )
        .delete(synchronize_session=False)
    )
    db.commit()
    if created:
        observability.capture(
            "user_blocked", str(blocker.id), {"target_type": "user", "removed_follows": unfollowed}
        )


def unblock_user(db: Session, blocker: User, username: str) -> None:
    target = _target(db, username)
    removed = (
        db.query(Block)
        .filter(Block.blocker_id == blocker.id, Block.blocked_id == target.id)
        .delete(synchronize_session=False)
    )
    db.commit()
    if removed:
        observability.capture("user_unblocked", str(blocker.id), {"target_type": "user"})


def build_blocked_users_query(db: Session, blocker_id: UUID):
    return (
        db.query(
            User.username.label("username"),
            func.concat_ws(" ", User.first_name, func.nullif(User.last_name, "")).label("name"),
            UserAvatar.svg_data.label("avatar_url"),
            Block.created_at.label("blocked_at"),
        )
        .select_from(Block)
        .join(User, User.id == Block.blocked_id)
        .outerjoin(UserAvatar, UserAvatar.user_id == User.id)
        .filter(Block.blocker_id == blocker_id, active_user_clause())
        .order_by(Block.created_at.desc(), Block.id)
    )
