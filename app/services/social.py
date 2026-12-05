from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import and_, exists, false, func, or_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, aliased

from app.models.avatars import UserAvatar
from app.models.follows import Follow
from app.models.notifications import NotificationType
from app.models.users import User
from app.services.blocks import is_blocked_between, not_blocked_clause
from app.services.notifications import notify
from app.services.visibility import active_user_clause, is_active_user


def users_follow_status(db: Session, user_id: UUID, other_user_id: UUID) -> dict:
    rows = (
        db.query(Follow.follower_id, Follow.following_id)
        .filter(
            or_(
                and_(
                    Follow.follower_id == user_id,
                    Follow.following_id == other_user_id,
                ),
                and_(
                    Follow.follower_id == other_user_id,
                    Follow.following_id == user_id,
                ),
            )
        )
        .all()
    )

    you_follow = any(row.follower_id == user_id for row in rows)
    follows_you = any(row.follower_id == other_user_id for row in rows)

    return {
        "you_follow": you_follow,
        "follows_you": follows_you,
        "friends": you_follow and follows_you,
    }


def is_users_friends(db: Session, user_id: UUID, other_user_id: UUID) -> bool:
    return users_follow_status(db, user_id, other_user_id)["friends"]


def display_name():
    return func.concat_ws(" ", User.first_name, func.nullif(User.last_name, ""))


def viewer_relationship(viewer_id: UUID | None):
    if viewer_id is None:
        return false().label("you_follow"), false().label("follows_you")
    outgoing = aliased(Follow)
    incoming = aliased(Follow)
    return (
        exists()
        .where(outgoing.follower_id == viewer_id, outgoing.following_id == User.id)
        .label("you_follow"),
        exists()
        .where(incoming.follower_id == User.id, incoming.following_id == viewer_id)
        .label("follows_you"),
    )


def build_followers_query(db: Session, target_user_id: UUID, current_user_id: UUID | None):
    return (
        db.query(
            User.username.label("username"),
            display_name().label("name"),
            UserAvatar.svg_data.label("avatar_url"),
            *viewer_relationship(current_user_id),
        )
        .select_from(Follow)
        .filter(Follow.following_id == target_user_id)
        .join(User, User.id == Follow.follower_id)
        .outerjoin(UserAvatar, User.id == UserAvatar.user_id)
        .filter(active_user_clause(), not_blocked_clause(current_user_id, User.id))
        .order_by(Follow.created_at.desc(), Follow.id)
    )


def build_following_query(db: Session, target_user_id: UUID, current_user_id: UUID | None):
    return (
        db.query(
            User.username.label("username"),
            display_name().label("name"),
            UserAvatar.svg_data.label("avatar_url"),
            *viewer_relationship(current_user_id),
        )
        .select_from(Follow)
        .filter(Follow.follower_id == target_user_id)
        .join(User, User.id == Follow.following_id)
        .outerjoin(UserAvatar, User.id == UserAvatar.user_id)
        .filter(active_user_clause(), not_blocked_clause(current_user_id, User.id))
        .order_by(Follow.created_at.desc(), Follow.id)
    )


def build_suggested_users_query(db: Session, current_user_id: UUID):
    followed_subquery = db.query(Follow.following_id).filter(Follow.follower_id == current_user_id)

    return (
        db.query(
            User.username.label("username"),
            display_name().label("name"),
            UserAvatar.svg_data.label("avatar_url"),
            User.bio.label("bio"),
            User.xp_points.label("xp_points"),
        )
        .select_from(User)
        .outerjoin(UserAvatar, User.id == UserAvatar.user_id)
        .filter(
            User.id != current_user_id,
            active_user_clause(),
            ~User.id.in_(followed_subquery),
            not_blocked_clause(current_user_id, User.id),
        )
        .order_by(User.xp_points.desc(), User.created_at.desc(), User.id)
    )


def follow_user(db: Session, follower: User, username: str) -> None:
    target = db.query(User).filter(User.username == username).first()
    if not target or is_blocked_between(db, follower.id, target.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User Not Found")

    if not is_active_user(target):
        raise HTTPException(status.HTTP_410_GONE, "User Inactive")

    if follower.id == target.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Can't Follow Your Self")

    statement = (
        insert(Follow)
        .values(follower_id=follower.id, following_id=target.id)
        .on_conflict_do_nothing(constraint="following_follower_uc")
    )
    inserted = db.execute(statement.returning(Follow.follower_id)).first()
    if inserted:
        notify(db, target.id, NotificationType.FOLLOW, actor_id=follower.id)
    db.commit()


def unfollow_user(db: Session, follower: User, username: str) -> None:
    target = db.query(User).filter(User.username == username).first()
    if not target:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User Not Found")

    db.query(Follow).filter(
        Follow.follower_id == follower.id, Follow.following_id == target.id
    ).delete()
    db.commit()
