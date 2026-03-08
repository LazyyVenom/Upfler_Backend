from typing import Optional
from fastapi import APIRouter, HTTPException, Depends, Path, Query, status
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.core.dependencies import get_current_user, get_optional_current_user
from app.models.users import User
from uuid import UUID
from app.schemas.analysis.habit_stats import HabitStatsResponse
from app.utils.habits_stats_utils import resolve_date_range, build_habit_stats
from app.utils.social_features_utils import is_users_friends

router = APIRouter(prefix="/habits", tags=["Habits Analysis Stats"])


@router.get("/me/{habit_id}/stats", response_model=HabitStatsResponse)
def get_my_habit_stats(
    habit_id: UUID = Path(..., description="Habit template ID"),
    year: Optional[int] = Query(None, ge=2000, le=2100),
    month: Optional[int] = Query(None, ge=1, le=12),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    start_date, end_date = resolve_date_range(year, month)
    return build_habit_stats(db, habit_id, user.id, start_date, end_date, mine=True)


@router.get(
    "/users/{username}/{habit_id}/stats/processed", response_model=HabitStatsResponse
)
def get_public_user_habit_stats(
    username: str = Path(
        ..., description="The username of the user whose stats are being requested"
    ),
    habit_id: UUID = Path(..., description="The ID of the habit template"),
    year: Optional[int] = Query(None, ge=2000, le=2100),
    month: Optional[int] = Query(None, ge=1, le=12),
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_optional_current_user),
):
    target_user = db.query(User).filter(User.username == username).first()
    if not target_user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")

    is_friend = bool(user and is_users_friends(db, user.id, target_user.id))

    start_date, end_date = resolve_date_range(year, month)
    return build_habit_stats(
        db, habit_id, target_user.id, start_date, end_date, is_friend=is_friend
    )
