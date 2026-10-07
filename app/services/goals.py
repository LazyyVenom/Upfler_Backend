from uuid import UUID

from sqlalchemy.orm import Session

from app.models.goals import Goal
from app.schemas.goals import GoalCreationRequest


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
