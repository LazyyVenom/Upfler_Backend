from datetime import timedelta
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import Uuid, and_, case, exists, func, or_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.avatars import UserAvatar
from app.models.comments import PostComment
from app.models.notifications import (
    CATEGORY_BY_TYPE,
    Notification,
    NotificationCategory,
    NotificationPreferences,
    NotificationType,
)
from app.models.posts import Post
from app.models.users import User
from app.schemas.notifications import NotificationActor, NotificationResponse
from app.services.blocks import is_blocked_between, not_blocked_clause
from app.services.post_visibility import visible_post_clause
from app.services.visibility import active_user_clause


def get_preferences(db: Session, user_id: UUID) -> NotificationPreferences:
    db.execute(
        insert(NotificationPreferences)
        .values(user_id=user_id)
        .on_conflict_do_nothing(index_elements=["user_id"])
    )
    return (
        db.query(NotificationPreferences).filter(NotificationPreferences.user_id == user_id).one()
    )


def read_preferences(db: Session, user_id: UUID) -> NotificationPreferences:
    prefs = get_preferences(db, user_id)
    db.commit()
    return prefs


def update_preferences(
    db: Session, user_id: UUID, social_alerts: bool | None, streak_reminders: bool | None
) -> NotificationPreferences:
    prefs = get_preferences(db, user_id)
    if social_alerts is not None:
        prefs.social_alerts = social_alerts
    if streak_reminders is not None:
        prefs.streak_reminders = streak_reminders
    db.commit()
    db.refresh(prefs)
    return prefs


REPEAT_WINDOW = timedelta(hours=24)


def _entity_key(entity_id) -> str:
    return "" if entity_id is None else str(entity_id)


def notify(
    db: Session,
    user_id: UUID,
    type: NotificationType,
    actor_id: UUID | None = None,
    entity_id=None,
    payload: dict | None = None,
    refresh: bool = False,
) -> None:
    if actor_id is not None and actor_id == user_id:
        return
    if actor_id is not None and is_blocked_between(db, user_id, actor_id):
        return
    category = CATEGORY_BY_TYPE[type]
    if category == NotificationCategory.SOCIAL:
        social_alerts = (
            db.query(NotificationPreferences.social_alerts)
            .filter(NotificationPreferences.user_id == user_id)
            .scalar()
        )
        if social_alerts is False:
            return
    key = _entity_key(entity_id)

    if actor_id is None:
        existing = (
            db.query(Notification)
            .filter(
                Notification.user_id == user_id,
                Notification.actor_id.is_(None),
                Notification.type == type.value,
                Notification.entity_key == key,
            )
            .first()
        )
        if existing:
            existing.payload = payload
            existing.read_at = None
            existing.created_at = func.now()
        else:
            db.add(
                Notification(
                    user_id=user_id,
                    type=type.value,
                    category=category.value,
                    entity_key=key,
                    payload=payload,
                )
            )
        return

    statement = insert(Notification).values(
        user_id=user_id,
        actor_id=actor_id,
        type=type.value,
        category=category.value,
        entity_key=key,
        payload=payload,
    )
    if refresh:
        read_at, created_at = None, func.now()
    else:
        recent = Notification.created_at > func.now() - REPEAT_WINDOW
        read_at = case((recent, Notification.read_at), else_=None)
        created_at = case((recent, Notification.created_at), else_=func.now())
    db.execute(
        statement.on_conflict_do_update(
            constraint="notification_dedupe_uc",
            set_={
                "payload": statement.excluded.payload,
                "read_at": read_at,
                "created_at": created_at,
            },
        )
    )


def retract(
    db: Session, user_id: UUID, type: NotificationType, actor_id: UUID, entity_id=None
) -> None:
    db.query(Notification).filter(
        Notification.user_id == user_id,
        Notification.actor_id == actor_id,
        Notification.type == type.value,
        Notification.entity_key == _entity_key(entity_id),
        Notification.read_at.is_(None),
    ).delete(synchronize_session=False)


def retract_entity(db: Session, user_id: UUID, type: NotificationType, entity_id) -> None:
    db.query(Notification).filter(
        Notification.user_id == user_id,
        Notification.type == type.value,
        Notification.entity_key == _entity_key(entity_id),
    ).delete(synchronize_session=False)


def retract_for_everyone(db: Session, type: NotificationType, entity_id) -> None:
    db.query(Notification).filter(
        Notification.type == type.value,
        Notification.entity_key == _entity_key(entity_id),
    ).delete(synchronize_session=False)


def retract_pointing_at(
    db: Session,
    user_id: UUID,
    type: NotificationType,
    actor_id: UUID,
    entity_id,
    payload_key: str,
    payload_value,
) -> None:
    db.query(Notification).filter(
        Notification.user_id == user_id,
        Notification.actor_id == actor_id,
        Notification.type == type.value,
        Notification.entity_key == _entity_key(entity_id),
        Notification.payload[payload_key].astext == str(payload_value),
    ).delete(synchronize_session=False)


POST_LINKED_TYPES = (NotificationType.COMMENT.value, NotificationType.MENTION.value)


def _actor_visible(user_id: UUID):
    return or_(
        Notification.actor_id.is_(None),
        and_(active_user_clause(), not_blocked_clause(user_id, Notification.actor_id)),
    )


def _target_visible(user_id: UUID):
    comment_id = Notification.payload["comment_id"].astext
    return or_(
        Notification.type.notin_(POST_LINKED_TYPES),
        and_(
            exists().where(
                Post.id == Notification.payload["post_id"].astext.cast(Uuid),
                visible_post_clause(user_id),
            ),
            or_(
                comment_id.is_(None),
                exists().where(
                    PostComment.id == comment_id.cast(Uuid),
                    PostComment.hidden_at.is_(None),
                ),
            ),
        ),
    )


def _visible(user_id: UUID):
    return and_(_actor_visible(user_id), _target_visible(user_id))


def build_notifications_query(
    db: Session, user_id: UUID, category: NotificationCategory | None, unread_only: bool
):
    query = (
        db.query(Notification, User, UserAvatar.svg_data)
        .outerjoin(User, User.id == Notification.actor_id)
        .outerjoin(UserAvatar, UserAvatar.user_id == Notification.actor_id)
        .filter(Notification.user_id == user_id, _visible(user_id))
    )
    if category:
        query = query.filter(Notification.category == category.value)
    if unread_only:
        query = query.filter(Notification.read_at.is_(None))
    return query.order_by(Notification.created_at.desc(), Notification.id)


def to_response(row) -> NotificationResponse:
    notification, actor, avatar = row
    return NotificationResponse(
        id=notification.id,
        type=notification.type,
        category=notification.category,
        entity_id=notification.entity_key or None,
        payload=notification.payload,
        read=notification.read_at is not None,
        created_at=notification.created_at,
        actor=NotificationActor(
            username=actor.username,
            name=" ".join(p for p in (actor.first_name, actor.last_name) if p),
            avatar_url=avatar or None,
        )
        if actor
        else None,
    )


def unread_count(db: Session, user_id: UUID) -> int:
    return (
        db.query(func.count(Notification.id))
        .outerjoin(User, User.id == Notification.actor_id)
        .filter(
            Notification.user_id == user_id,
            Notification.read_at.is_(None),
            _visible(user_id),
        )
        .scalar()
    )


def _owned(db: Session, user_id: UUID, notification_id: UUID) -> Notification:
    notification = (
        db.query(Notification)
        .filter(Notification.id == notification_id, Notification.user_id == user_id)
        .first()
    )
    if not notification:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found")
    return notification


def set_read(db: Session, user_id: UUID, notification_id: UUID, read: bool) -> None:
    notification = _owned(db, user_id, notification_id)
    notification.read_at = func.now() if read else None
    db.commit()


def mark_all_read(db: Session, user_id: UUID) -> None:
    db.query(Notification).filter(
        Notification.user_id == user_id, Notification.read_at.is_(None)
    ).update({Notification.read_at: func.now()}, synchronize_session=False)
    db.commit()


def delete_notification(db: Session, user_id: UUID, notification_id: UUID) -> None:
    db.delete(_owned(db, user_id, notification_id))
    db.commit()
