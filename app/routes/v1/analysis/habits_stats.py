from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, get_optional_current_user
from app.db.database import get_db
from app.models.users import User
from app.schemas.analysis.habit_stats import HabitOverviewResponse, HabitStatsResponse
from app.services.habit_stats import (
    build_habit_stats,
    build_overview,
    resolve_date_range,
)
from app.services.social import is_users_friends
from app.services.users import get_user_by_username

router = APIRouter(prefix="/habits", tags=["Habits Analysis Stats"])


@router.get("/me/stats/overview", response_model=HabitOverviewResponse)
def get_habits_overview(
    days: int = Query(10, ge=1, le=31),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return build_overview(db, user, days)


@router.get("/me/{habit_id}/stats", response_model=HabitStatsResponse)
def get_my_habit_stats(
    habit_id: UUID = Path(..., description="Habit template ID"),
    year: int | None = Query(None, ge=2000, le=2100),
    month: int | None = Query(None, ge=1, le=12),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    start_date, end_date = resolve_date_range(year, month, user.timezone)
    return build_habit_stats(
        db, habit_id, user.id, start_date, end_date, mine=True, tz_name=user.timezone
    )


@router.get(
    "/users/{username}/{habit_id}/stats/processed", response_model=HabitStatsResponse
)
def get_public_user_habit_stats(
    username: str = Path(
        ..., description="The username of the user whose stats are being requested"
    ),
    habit_id: UUID = Path(..., description="The ID of the habit template"),
    year: int | None = Query(None, ge=2000, le=2100),
    month: int | None = Query(None, ge=1, le=12),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_current_user),
):
    target_user = get_user_by_username(db, username)

    is_friend = bool(user and is_users_friends(db, user.id, target_user.id))

    start_date, end_date = resolve_date_range(year, month, target_user.timezone)
    return build_habit_stats(
        db,
        habit_id,
        target_user.id,
        start_date,
        end_date,
        mine=bool(user and user.id == target_user.id),
        is_friend=is_friend,
        tz_name=target_user.timezone,
    )
