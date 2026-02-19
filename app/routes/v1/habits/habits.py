from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from app.models.users import User
from app.db.database import get_db
from app.core.dependencies import get_current_user
from app.schemas.habits import (
    HabitTemplateResponse, HabitLogGetRequest, HabitTemplatePostRequest,
    HabitLogPatchRequest, HabitLogPostRequest
)

router = APIRouter(prefix="/habits", tags=["Habits"])

router.get("/templates", response_model=HabitTemplateResponse)
def get_habit_templates(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    pass

router.post("/templates", response_model=HabitTemplateResponse)
def get_habit_templates(request: HabitTemplatePostRequest,db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    pass

router.get("/taken", response_model=HabitTemplateResponse)
def get_taken_habits(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    pass

router.get("/logs", response_model=str)
def get_habit_logs(request: HabitLogGetRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    pass

router.post("/logs", response_model=str)
def add_habit_logs(request: HabitLogPostRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    pass

router.patch("/logs", response_model=str)
def update_habit_logs(request: HabitLogPatchRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    pass

