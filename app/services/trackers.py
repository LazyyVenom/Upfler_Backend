import math
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.trackers import ProgressTracker, ProgressTrackerEntry, TrackerUnit
from app.models.users import User
from app.schemas.trackers import TrackerCreate, TrackerUpdate, UnitCreate


def _get_tracker(db: Session, user: User, tracker_id: UUID, lock: bool = False) -> ProgressTracker:
    query = db.query(ProgressTracker).filter(
        ProgressTracker.id == tracker_id, ProgressTracker.user_id == user.id
    )
    if lock:
        query = query.with_for_update()
    tracker = query.first()
    if not tracker:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tracker not found")
    return tracker


def list_trackers(db: Session, user: User) -> list[ProgressTracker]:
    return (
        db.query(ProgressTracker)
        .filter(ProgressTracker.user_id == user.id)
        .order_by(ProgressTracker.created_at, ProgressTracker.id)
        .all()
    )


def get_profile_trackers(db: Session, user_id: UUID):
    return (
        db.query(ProgressTracker)
        .filter(ProgressTracker.user_id == user_id)
        .order_by(ProgressTracker.created_at, ProgressTracker.id)
    )


def create_tracker(db: Session, user: User, data: TrackerCreate) -> ProgressTracker:
    tracker = ProgressTracker(user_id=user.id, **data.model_dump())
    db.add(tracker)
    db.commit()
    db.refresh(tracker)
    return tracker


def update_tracker(
    db: Session, user: User, tracker_id: UUID, data: TrackerUpdate
) -> ProgressTracker:
    tracker = _get_tracker(db, user, tracker_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        if value is None and field not in ("unit_label", "color_theme"):
            continue
        setattr(tracker, field, value)
    db.commit()
    db.refresh(tracker)
    return tracker


def delete_tracker(db: Session, user: User, tracker_id: UUID) -> None:
    tracker = _get_tracker(db, user, tracker_id)
    db.delete(tracker)
    db.commit()


def _finite_or_422(value: float) -> float:
    if not math.isfinite(value):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Value is out of range")
    return value


def add_entry(
    db: Session, user: User, tracker_id: UUID, amount: float, note: str | None
) -> ProgressTracker:
    tracker = _get_tracker(db, user, tracker_id, lock=True)
    db.add(ProgressTrackerEntry(tracker_id=tracker.id, amount=amount, note=note))
    tracker.current_value = _finite_or_422((tracker.current_value or 0) + amount)
    db.commit()
    db.refresh(tracker)
    return tracker


def set_value(
    db: Session, user: User, tracker_id: UUID, value: float, note: str | None
) -> ProgressTracker:
    tracker = _get_tracker(db, user, tracker_id, lock=True)
    delta = _finite_or_422(value - (tracker.current_value or 0))
    db.add(ProgressTrackerEntry(tracker_id=tracker.id, amount=delta, note=note))
    tracker.current_value = value
    db.commit()
    db.refresh(tracker)
    return tracker


def delete_entry(db: Session, user: User, tracker_id: UUID, entry_id: UUID) -> None:
    tracker = _get_tracker(db, user, tracker_id, lock=True)
    entry = (
        db.query(ProgressTrackerEntry)
        .filter(ProgressTrackerEntry.id == entry_id, ProgressTrackerEntry.tracker_id == tracker.id)
        .first()
    )
    if not entry:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Entry not found")
    tracker.current_value = _finite_or_422((tracker.current_value or 0) - entry.amount)
    db.delete(entry)
    db.commit()


def list_entries(
    db: Session, user: User, tracker_id: UUID, limit: int
) -> list[ProgressTrackerEntry]:
    tracker = _get_tracker(db, user, tracker_id)
    return (
        db.query(ProgressTrackerEntry)
        .filter(ProgressTrackerEntry.tracker_id == tracker.id)
        .order_by(ProgressTrackerEntry.created_at.desc(), ProgressTrackerEntry.id)
        .limit(limit)
        .all()
    )


def list_units(db: Session, user_id: UUID) -> list[TrackerUnit]:
    return (
        db.query(TrackerUnit)
        .filter(or_(TrackerUnit.is_system.is_(True), TrackerUnit.user_id == user_id))
        .order_by(TrackerUnit.is_system.desc(), TrackerUnit.label)
        .all()
    )


def create_unit(db: Session, user: User, data: UnitCreate) -> TrackerUnit:
    unit = TrackerUnit(user_id=user.id, is_system=False, **data.model_dump())
    db.add(unit)
    db.commit()
    db.refresh(unit)
    return unit


def delete_unit(db: Session, user: User, unit_id: UUID) -> None:
    unit = db.query(TrackerUnit).filter(TrackerUnit.id == unit_id).first()
    if unit and unit.is_system:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "System units cannot be deleted")
    if not unit or unit.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unit not found")
    db.delete(unit)
    db.commit()
