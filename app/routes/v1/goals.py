from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.models.users import User
from app.core.dependencies import get_current_user


router = APIRouter(prefix="/xp", tags=["XP"])

@router.get("/me", response_model=XPStatus)
def get_self_xp_info(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return {}