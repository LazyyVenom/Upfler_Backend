from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.models.users import User
from app.core.dependencies import get_current_user
from app.schemas.xp import XPStatus
from app.utils.xp_status_utils import get_xp_status

router = APIRouter(prefix="/xp", tags=["XP"])


@router.get("/me", response_model=XPStatus)
def get_self_xp_info(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    cur_xp = user.xp_points
    return get_xp_status(db, cur_xp)

