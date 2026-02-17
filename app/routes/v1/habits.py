from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from app.models.users import Users
from app.db.database import get_db
from app.core.dependencies import get_current_user
from app.schemas.habits import HabitTemplateResponse

router = APIRouter(prefix="/habits", tags=["Habits"])

router.get("/templates", response_model=HabitTemplateResponse)
def get_habit_templates(db: Session = Depends(get_db), user: Users = Depends(get_current_user)):
    pass

router.get("/taken", response_model=HabitTemplateResponse)
def get_taken_habits(db: Session = Depends(get_db), user: Users = Depends(get_current_user)):
    pass
