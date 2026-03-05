from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, status, Path, Query
from sqlalchemy.orm import Session
from app.models.users import User
from app.models.habits.habit_loggings import HabitLogging
from app.models.habits.user_habits import UserHabit
from app.db.database import get_db
from app.core.dependencies import get_current_user
from uuid import UUID
from datetime import date
from app.schemas.habits import (
    HabitLogResponse,
    HabitLogPostRequest,
)

router = APIRouter(prefix="/habits/logs", tags=["Habits"])


@router.get("", response_model=List[HabitLogResponse])
def get_habit_logs(
    template_id: Optional[UUID] = Query(None),
    log_date: Optional[date] = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = db.query(HabitLogging).filter(HabitLogging.user_id == user.id)
    if template_id:
        query = query.filter(HabitLogging.template_id == template_id)
    if log_date:
        query = query.filter(HabitLogging.date == log_date)
    return query.order_by(HabitLogging.date.desc()).all()


@router.post("", response_model=HabitLogResponse)
def add_habit_logs(
    request: HabitLogPostRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    user_habit = (
        db.query(UserHabit)
        .filter(
            UserHabit.user_id == user.id, UserHabit.template_id == request.template_id
        )
        .first()
    )
    if not user_habit:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Habit not found for user")

    existing = (
        db.query(HabitLogging)
        .filter(
            HabitLogging.user_id == user.id,
            HabitLogging.template_id == request.template_id,
            HabitLogging.date == request.date,
        )
        .first()
    )
    if existing:
        existing.value = request.value
        existing.log_note = request.log_note
        db.commit()
        db.refresh(existing)
        return existing

    log = HabitLogging(
        user_id=user.id,
        template_id=request.template_id,
        value=request.value,
        date=request.date,
        log_note=request.log_note,
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return log
