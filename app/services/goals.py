from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.goals import Goal
from app.schemas.goals import GoalCreationRequest, GoalUpdateRequest


def get_user_goals(db: Session, user_id: UUID):
    goals = (
        db.query(Goal)
        .filter(
            Goal.user_id == user_id,
        )
        .order_by(Goal.created_at)
    )
    return goals


def create_goal(db: Session, user_id: UUID, request: GoalCreationRequest) -> Goal:
    goal = Goal(
        user_id=user_id,
        title=request.title,
        description=request.description,
        quote=request.quote,
        publishing_type=request.publishing_type,
    )
    db.add(goal)
    db.commit()
    db.refresh(goal)
    return goal


def _get_owned_goal(db: Session, user_id: UUID, goal_id: UUID) -> Goal:
    goal = db.query(Goal).filter(Goal.id == goal_id, Goal.user_id == user_id).first()
    if not goal:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Goal not found")
    return goal


def update_goal(
    db: Session, user_id: UUID, goal_id: UUID, request: GoalUpdateRequest
) -> Goal:
    goal = _get_owned_goal(db, user_id, goal_id)
    for field in request.model_fields_set:
        value = getattr(request, field)
        if value is None and field in ("title", "publishing_type"):
            continue
        setattr(goal, field, value)
    db.commit()
    db.refresh(goal)
    return goal


def delete_goal(db: Session, user_id: UUID, goal_id: UUID) -> None:
    goal = _get_owned_goal(db, user_id, goal_id)
    db.delete(goal)
    db.commit()
