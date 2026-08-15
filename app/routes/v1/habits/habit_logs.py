from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.models.users import User
from app.schemas.habits import HabitLogPostRequest, HabitLogResponse
from app.services.habits import log_habit

router = APIRouter(prefix="/habits/logs", tags=["Habits"])


@router.post("", response_model=HabitLogResponse, status_code=status.HTTP_200_OK)
def add_habit_logs(
    request: HabitLogPostRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return log_habit(db, user.id, request)
