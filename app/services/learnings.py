from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.learnings import Learning
from app.models.rewards import RewardSource
from app.models.users import User
from app.schemas.learnings import LearningCreate, LearningUpdate
from app.schemas.rewards import RewardSummary
from app.services.rewards import award, revoke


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
    if data.takeaway is not None:
        learning.takeaway = data.takeaway
    if data.category is not None:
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
