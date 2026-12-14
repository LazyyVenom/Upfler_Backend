from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.core.rate_limit import TRACKERS, limit_user
from app.db.database import get_db
from app.models.users import User
from app.schemas.trackers import (
    EntryCreate,
    EntryResponse,
    SetValueRequest,
    TrackerCreate,
    TrackerResponse,
    TrackerUpdate,
    UnitCreate,
    UnitResponse,
)
from app.services import trackers as trackers_service

router = APIRouter(tags=["Progress Trackers"])


@router.get("/progress-trackers", response_model=list[TrackerResponse])
def list_trackers(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return trackers_service.list_trackers(db, user)


@router.post(
    "/progress-trackers",
    response_model=TrackerResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[limit_user(TRACKERS)],
)
def create_tracker(
    request: TrackerCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return trackers_service.create_tracker(db, user, request)


@router.patch("/progress-trackers/{tracker_id}", response_model=TrackerResponse)
def update_tracker(
    request: TrackerUpdate,
    tracker_id: UUID = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return trackers_service.update_tracker(db, user, tracker_id, request)


@router.delete("/progress-trackers/{tracker_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_tracker(
    tracker_id: UUID = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    trackers_service.delete_tracker(db, user, tracker_id)


@router.post("/progress-trackers/{tracker_id}/entries", response_model=TrackerResponse)
def add_entry(
    request: EntryCreate,
    tracker_id: UUID = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return trackers_service.add_entry(db, user, tracker_id, request.amount, request.note)


@router.put("/progress-trackers/{tracker_id}/value", response_model=TrackerResponse)
def set_value(
    request: SetValueRequest,
    tracker_id: UUID = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return trackers_service.set_value(db, user, tracker_id, request.value, request.note)


@router.get("/progress-trackers/{tracker_id}/entries", response_model=list[EntryResponse])
def list_entries(
    tracker_id: UUID = Path(...),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return trackers_service.list_entries(db, user, tracker_id, limit)


@router.delete(
    "/progress-trackers/{tracker_id}/entries/{entry_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_entry(
    tracker_id: UUID = Path(...),
    entry_id: UUID = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    trackers_service.delete_entry(db, user, tracker_id, entry_id)


@router.get("/tracker-units", response_model=list[UnitResponse])
def list_units(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return trackers_service.list_units(db, user.id)


@router.post(
    "/tracker-units",
    response_model=UnitResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[limit_user(TRACKERS)],
)
def create_unit(
    request: UnitCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return trackers_service.create_unit(db, user, request)


@router.delete("/tracker-units/{unit_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_unit(
    unit_id: UUID = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    trackers_service.delete_unit(db, user, unit_id)
