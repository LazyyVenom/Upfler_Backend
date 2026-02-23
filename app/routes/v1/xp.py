from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.models.users import User
from app.core.dependencies import get_current_user
from app.schemas.xp import XPStatus
from app.models.levels import Level

router = APIRouter(prefix="/xp", tags=["XP"])

@router.get("/me", response_model=XPStatus)
def get_self_xp_info(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    cur_xp = user.xp_points
    level: Level = db.query(Level).filter(Level.required_xp <= cur_xp).order_by(Level.required_xp.desc()).first()

    if level:
        cur_level = level.level_number
        current_tier = level.level_category.value
        level_name = level.name
        next_level = db.query(Level).filter(Level.required_xp > cur_xp).order_by(Level.required_xp.asc()).first()
        next_level_xp = next_level.required_xp if next_level else cur_xp
    else:
        cur_level = 0
        current_tier = "STRAY"
        next_level = db.query(Level).order_by(Level.required_xp.asc()).first()
        next_level_xp = next_level.required_xp if next_level else cur_xp
        level_name = "404"
    
    return {
        "xp" : cur_xp,
        "level" : cur_level,
        "required_xp" : next_level_xp,
        "level_name" : level_name,
        "tier" : current_tier.title()
    }