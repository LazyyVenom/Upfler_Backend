from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import exists, func
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.orm import Session

from app.models.enums import PublishingType
from app.models.learnings import Learning
from app.models.posts import Post, PostAttachment
from app.models.rewards import RewardSource
from app.models.users import User
from app.schemas.learnings import LearningCreate, LearningDetailResponse, LearningUpdate
from app.schemas.rewards import RewardSummary
from app.services.blocks import is_blocked_between
from app.services.post_visibility import visible_post_clause
from app.services.posts import build_author_info
from app.services.rewards import award, revoke
from app.services.social import users_follow_status
from app.services.visibility import is_active_user


def create_learning(
    db: Session, user: User, data: LearningCreate
) -> tuple[Learning, RewardSummary | None]:
    learning = Learning(
        user_id=user.id,
        title=data.title,
        takeaway=data.takeaway,
        category=data.category,
        publishing_type=data.publishing_type,
    )
    db.add(learning)
    db.flush()
    rewards = award(db, user, RewardSource.LEARNING_CREATE, str(learning.id))
    db.commit()
    db.refresh(learning)
    return learning, rewards


def get_profile_learnings(db: Session, user_id: UUID):
    return (
        db.query(Learning)
        .filter(Learning.user_id == user_id, Learning.deleted_at.is_(None))
        .order_by(Learning.created_at.desc(), Learning.id)
    )


def get_user_learnings(
    db: Session, user_id: UUID, page: int, size: int
) -> tuple[list[Learning], int]:
    query = db.query(Learning).filter(Learning.user_id == user_id, Learning.deleted_at.is_(None))
    items = (
        query.order_by(Learning.created_at.desc(), Learning.id)
        .offset((page - 1) * size)
        .limit(size)
        .all()
    )
    return items, query.count()


def get_user_learning_categories(db: Session, user_id: UUID, limit: int) -> list[str]:
    key = func.lower(Learning.category)
    last_used = func.max(Learning.updated_at)
    latest = func.array_agg(aggregate_order_by(Learning.category, Learning.updated_at.desc()))[1]
    rows = (
        db.query(latest)
        .filter(
            Learning.user_id == user_id,
            Learning.deleted_at.is_(None),
            Learning.category.isnot(None),
        )
        .group_by(key)
        .order_by(last_used.desc(), func.count().desc(), key)
        .limit(limit)
        .all()
    )
    return [row[0] for row in rows]


def update_learning(db: Session, user: User, learning_id: UUID, data: LearningUpdate) -> Learning:
    learning = (
        db.query(Learning)
        .filter(
            Learning.id == learning_id,
            Learning.user_id == user.id,
            Learning.deleted_at.is_(None),
        )
        .first()
    )
    if not learning:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Learning not found")

    if data.title is not None:
        learning.title = data.title
    if "takeaway" in data.model_fields_set:
        learning.takeaway = data.takeaway
    if "category" in data.model_fields_set:
        learning.category = data.category
    if data.publishing_type is not None:
        learning.publishing_type = data.publishing_type

    db.commit()
    db.refresh(learning)
    return learning


def delete_learning(db: Session, user: User, learning_id: UUID) -> None:
    learning = (
        db.query(Learning)
        .filter(
            Learning.id == learning_id,
            Learning.user_id == user.id,
            Learning.deleted_at.is_(None),
        )
        .with_for_update()
        .first()
    )
    if not learning:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Learning not found")

    revoke(db, user, RewardSource.LEARNING_CREATE, str(learning.id))
    learning.deleted_at = func.now()
    db.commit()


def _attached_to_visible_post(db: Session, learning_id: UUID, viewer_id: UUID | None) -> bool:
    return db.query(
        exists().where(
            PostAttachment.learning_id == learning_id,
            PostAttachment.post_id == Post.id,
            visible_post_clause(viewer_id),
        )
    ).scalar()


def get_learning_detail(
    db: Session, learning_id: UUID, viewer: User | None
) -> LearningDetailResponse:
    learning = (
        db.query(Learning).filter(Learning.id == learning_id, Learning.deleted_at.is_(None)).first()
    )
    viewer_id = viewer.id if viewer else None
    owner = learning.user if learning else None
    is_owner = viewer_id is not None and owner is not None and owner.id == viewer_id

    visible = False
    if owner is not None and is_blocked_between(db, viewer_id, owner.id):
        owner = None
    if owner is not None and (is_owner or is_active_user(owner)):
        if is_owner or learning.publishing_type == PublishingType.PUBLIC:
            visible = True
        elif (
            learning.publishing_type == PublishingType.FRIENDS
            and viewer_id is not None
            and users_follow_status(db, viewer_id, owner.id)["friends"]
        ):
            visible = True
        else:
            visible = _attached_to_visible_post(db, learning.id, viewer_id)
    if not visible:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Learning not found")

    return LearningDetailResponse(
        id=learning.id,
        title=learning.title,
        takeaway=learning.takeaway,
        category=learning.category,
        publishing_type=learning.publishing_type,
        created_at=learning.created_at,
        updated_at=learning.updated_at,
        author=build_author_info(db, owner),
        is_owner=is_owner,
    )
