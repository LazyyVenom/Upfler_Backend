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
    HabitLogPatchRequest,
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
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Log already exists for this date"
        )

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


@router.patch("/{log_id}", response_model=HabitLogResponse)
def update_habit_logs(
    request: HabitLogPatchRequest,
    log_id: UUID = Path(..., description="Log ID to update"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    log = (
        db.query(HabitLogging)
        .filter(HabitLogging.id == log_id, HabitLogging.user_id == user.id)
        .first()
    )
    if not log:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Log not found")

    if request.date and request.date != log.date:
        conflict = (
            db.query(HabitLogging)
            .filter(
                HabitLogging.user_id == user.id,
                HabitLogging.template_id == log.template_id,
                HabitLogging.date == request.date,
                HabitLogging.id != log_id,
            )
            .first()
        )
        if conflict:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "Log already exists for the new date"
            )

    if request.value is not None:
        log.value = request.value
    if request.date is not None:
        log.date = request.date
    if request.log_note is not None:
        log.log_note = request.log_note

    db.commit()
    db.refresh(log)
    return log
