from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, is_watch_request
from app.db.database import get_db
from app.models.users import User
from app.schemas.focus import (
    FocusSessionCreate,
    FocusSessionResponse,
    FocusSettingsResponse,
    FocusSettingsUpdate,
    FocusStatsResponse,
)
from app.services import focus as focus_service
from app.services import watch_events

router = APIRouter(prefix="/focus", tags=["Focus"])


@router.post("/sessions", response_model=FocusSessionResponse, status_code=status.HTTP_201_CREATED)
def create_focus_session(
    request: FocusSessionCreate,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    watch: bool = Depends(is_watch_request),
):
    session, rewards, created = focus_service.create_session(db, user, request)
    if not created:
        response.status_code = status.HTTP_200_OK
    elif watch:
        watch_events.focus_session(user, session)
    result = FocusSessionResponse.model_validate(session, from_attributes=True)
    result.rewards = rewards
    return result


@router.get("/sessions", response_model=list[FocusSessionResponse])
def list_focus_sessions(
    from_date: date | None = Query(None),
    to_date: date | None = Query(None),
    template_id: UUID | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return focus_service.list_sessions(db, user, from_date, to_date, template_id, limit)


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_focus_session(
    session_id: UUID = Path(...),
    revert_log: bool = Query(True),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    focus_service.delete_session(db, user, session_id, revert_log)


@router.get("/stats", response_model=FocusStatsResponse)
def get_focus_stats(
    from_date: date | None = Query(None),
    to_date: date | None = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return focus_service.focus_stats(db, user, from_date, to_date)


@router.get("/settings", response_model=FocusSettingsResponse)
def get_focus_settings(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return focus_service.get_settings(db, user)


@router.put("/settings", response_model=FocusSettingsResponse)
def put_focus_settings(
    request: FocusSettingsUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    watch: bool = Depends(is_watch_request),
):
    previous = watch_events.focus_habit(db, user) if watch else None
    settings = focus_service.update_settings(db, user, request)
    if watch:
        watch_events.focus_habit_changed(user, previous, request)
    return settings
