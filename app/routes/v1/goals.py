from fastapi import APIRouter, Depends, status
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.models.users import User
from app.schemas.goals import GoalCreationRequest, GoalResponse
from app.services import goals as goals_service

router = APIRouter(prefix="/goals", tags=["Goals"])


@router.get("/me", response_model=Page[GoalResponse])
def get_self_goals(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return paginate(goals_service.get_user_goals(db, user.id))


@router.post("", response_model=GoalResponse, status_code=status.HTTP_201_CREATED)
def create_goal(
    request: GoalCreationRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return goals_service.create_goal(db, user.id, request)
