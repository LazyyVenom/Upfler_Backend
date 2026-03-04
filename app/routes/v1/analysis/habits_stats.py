from typing import Optional
from fastapi import APIRouter, HTTPException, Depends, Path, status
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.core.dependencies import get_current_user, get_optional_current_user
from app.models.users import User
from uuid import UUID
from app.schemas.analysis.habit_stats import HabitStatsResponse

router = APIRouter(prefix="/habits")


@router.get("/me/{habit_id}/stats", response_model=HabitStatsResponse)
def get_my_habit_stats(
    habit_id: UUID = Path(..., "Get Stats for Own User Using Habit ID"),
    year: Optional[int] = None,
    month: Optional[int] = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    pass


@router.get("/users/{username}/{habit_id}/stats", response_model=HabitStatsResponse)
def get_public_user_habit_stats(
    user_id: str = Path(
        ..., description="The username of the user whose stats are being requested"
    ),
    habit_id: UUID = Path(..., description="The ID of the habit template"),
    year: Optional[int] = None,
    month: Optional[int] = None,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_optional_current_user),
):
    pass
