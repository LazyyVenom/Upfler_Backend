from uuid import UUID

from sqlalchemy.orm import Session

from app.models.goals import Goal


def get_user_goals(db: Session, user_id: UUID):
    goals = (
        db.query(Goal)
        .filter(
            Goal.user_id == user_id,
        )
        .order_by(Goal.created_at)
    )
    return goals
