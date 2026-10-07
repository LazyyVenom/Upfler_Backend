from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.models.users import User
from app.schemas.habits import HabitLogListItem, HabitLogPostRequest, HabitLogResponse
from app.services.habits import delete_habit_log, list_habit_logs, log_habit

router = APIRouter(prefix="/habits/logs", tags=["Habits"])


@router.post("", response_model=HabitLogResponse, status_code=status.HTTP_200_OK)
def add_habit_logs(
    request: HabitLogPostRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    log, rewards = log_habit(db, user, request)
    response = HabitLogResponse.model_validate(log, from_attributes=True)
    response.rewards = rewards
    return response


@router.get("", response_model=list[HabitLogListItem])
def get_habit_logs(
    template_id: UUID | None = Query(None),
    from_date: date | None = Query(None),
    to_date: date | None = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return list_habit_logs(db, user.id, template_id, from_date, to_date)


@router.delete("/{log_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_habit_log(
    log_id: UUID = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    delete_habit_log(db, user, log_id)
