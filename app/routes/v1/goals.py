from fastapi import APIRouter, Depends, Query, status
from datetime import datetime
from sqlalchemy.orm import Session
from app.utils.dates_utils import default_end_time, default_start_time
from app.db.database import get_db
from app.models.users import User
from app.core.dependencies import get_current_user
from app.schemas.goals import GoalResponse, GoalCreationRequest
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from app.models.goals import Goal

router = APIRouter(prefix="/goals", tags=["Goals"])


@router.get("/me", response_model=Page[GoalResponse])
def get_self_goals(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    goals = (
        db.query(Goal)
        .filter(
            Goal.user_id == user.id,
        )
        .order_by(Goal.created_at)
    )
    return paginate(goals)


@router.post("", response_model=GoalResponse, status_code=status.HTTP_201_CREATED)
def create_goal(
    request: GoalCreationRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    new_goal = Goal(
        user_id=user.id,
        title=request.title,
        description=request.description,
        quote=request.quote,
        publishing_type=request.publishing_type,
    )
    db.add(new_goal)
    db.commit()
    db.refresh(new_goal)
    return new_goal
