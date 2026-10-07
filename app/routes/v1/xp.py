from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.models.users import User
from app.schemas.rewards import XpHistoryPoint
from app.schemas.xp import XPStatus
from app.services.xp import get_xp_status, xp_history

router = APIRouter(prefix="/xp", tags=["XP"])


@router.get("/me", response_model=XPStatus)
def get_self_xp_info(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    cur_xp = user.xp_points
    return get_xp_status(db, cur_xp)


@router.get("/me/history", response_model=list[XpHistoryPoint])
def get_self_xp_history(
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return xp_history(db, user, days)
