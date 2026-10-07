from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.models.users import User
from app.schemas.leaderboards import (
    LeaderboardCategory,
    LeaderboardOut,
    LeaderboardPeriod,
    LeaderboardScope,
)
from app.services.leaderboards import get_leaderboard

router = APIRouter(prefix="/leaderboards", tags=["Leaderboards"])


@router.get("", response_model=LeaderboardOut)
def read_leaderboard(
    category: LeaderboardCategory = LeaderboardCategory.XP,
    period: LeaderboardPeriod = LeaderboardPeriod.WEEK,
    scope: LeaderboardScope = LeaderboardScope.GLOBAL,
    page: int = Query(1, ge=1, le=10_000),
    size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return get_leaderboard(db, user, category, period, scope, page, size)
