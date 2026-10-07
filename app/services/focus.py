import re
from datetime import date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.focus import FocusMode, FocusSession, UserFocusSettings
from app.models.habits.habit_loggings import HabitLogging
from app.models.habits.habit_templates import HabitTemplate
from app.models.rewards import RewardSource
from app.models.units import Unit
from app.models.users import User
from app.schemas.focus import FocusSessionCreate, FocusSettingsUpdate
from app.schemas.habits import HabitLogPostRequest, LogMode
from app.schemas.rewards import RewardSummary
from app.services.habits import _apply_log, get_user_habit
from app.services.rewards import award, revoke
from app.utils.dates import local_today, to_local_date

MINUTE_PATTERN = re.compile(r"^(min|mins|minute|minutes)$", re.IGNORECASE)
HOUR_PATTERN = re.compile(r"^(h|hr|hrs|hour|hours)$", re.IGNORECASE)
SECOND_PATTERN = re.compile(r"^(s|sec|secs|second|seconds)$", re.IGNORECASE)

MIN_REWARD_SECONDS = 300


def _matches(pattern: re.Pattern, *labels: str | None) -> bool:
    return any(label and pattern.match(label.strip()) for label in labels)


def minutes_to_unit_value(
    minutes: float, unit_name: str | None, unit_abbreviation: str | None
) -> float:
    if _matches(MINUTE_PATTERN, unit_name, unit_abbreviation):
        return round(minutes, 2)
    if _matches(HOUR_PATTERN, unit_name, unit_abbreviation):
        return max(round(minutes / 60, 1), 0.1)
    if _matches(SECOND_PATTERN, unit_name, unit_abbreviation):
        return round(minutes * 60)
    return 1


def _existing(db: Session, user: User, client_session_id: UUID) -> FocusSession | None:
    return (
        db.query(FocusSession)
        .filter(
            FocusSession.user_id == user.id,
            FocusSession.client_session_id == client_session_id,
        )
        .first()
    )


def create_session(
    db: Session, user: User, request: FocusSessionCreate
) -> tuple[FocusSession, RewardSummary | None, bool]:
    existing = _existing(db, user, request.client_session_id)
    if existing:
        return existing, None, False

    if request.template_id:
        get_user_habit(db, user.id, request.template_id)

    db.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"focus:{user.id}"))))
    overlapping = (
        db.query(FocusSession.id)
        .filter(
            FocusSession.user_id == user.id,
            FocusSession.client_session_id != request.client_session_id,
            FocusSession.started_at < request.ended_at,
            FocusSession.ended_at > request.started_at,
        )
        .first()
    )
    if overlapping:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Focus session overlaps an existing session"
        )

    session_id = db.execute(
        insert(FocusSession)
        .values(
            user_id=user.id,
            template_id=request.template_id,
            kind=request.kind.value,
            mode=request.mode.value,
            planned_seconds=request.planned_seconds,
            duration_seconds=request.duration_seconds,
            started_at=request.started_at,
            ended_at=request.ended_at,
            completed=request.completed,
            client_session_id=request.client_session_id,
        )
        .on_conflict_do_nothing(constraint="focus_client_session_uc")
        .returning(FocusSession.id)
    ).scalar_one_or_none()
    if session_id is None:
        db.rollback()
        return _existing(db, user, request.client_session_id), None, False
    session = db.get(FocusSession, session_id)

    is_focus = request.mode == FocusMode.FOCUS
    if is_focus and request.log_to_habit and request.template_id:
        unit = (
            db.query(Unit)
            .join(HabitTemplate, HabitTemplate.unit_id == Unit.id)
            .filter(HabitTemplate.id == request.template_id)
            .first()
        )
        if unit:
            value = minutes_to_unit_value(
                request.duration_seconds / 60, unit.name, unit.abbreviation
            )
            log, _ = _apply_log(
                db,
                user,
                HabitLogPostRequest(
                    template_id=request.template_id,
                    value=value,
                    date=min(
                        to_local_date(request.ended_at, user.timezone),
                        local_today(user.timezone),
                    ),
                    mode=LogMode.INCREMENT,
                ),
            )
            session.habit_log_id = log.id
            session.logged_value = value

    rewards = None
    if is_focus and request.completed and request.duration_seconds >= MIN_REWARD_SECONDS:
        rewards = award(db, user, RewardSource.FOCUS_SESSION, str(session.id))

    db.commit()
    db.refresh(session)
    return session, rewards, True


def list_sessions(
    db: Session,
    user: User,
    from_date: date | None,
    to_date: date | None,
    template_id: UUID | None,
    limit: int,
) -> list[FocusSession]:
    zone = _zone(user)
    query = db.query(FocusSession).filter(FocusSession.user_id == user.id)
    if template_id:
        query = query.filter(FocusSession.template_id == template_id)
    if from_date:
        query = query.filter(
            FocusSession.ended_at >= datetime.combine(from_date, time.min, tzinfo=zone)
        )
    if to_date:
        query = query.filter(
            FocusSession.ended_at
            < datetime.combine(to_date + timedelta(days=1), time.min, tzinfo=zone)
        )
    return query.order_by(FocusSession.ended_at.desc()).limit(limit).all()


def delete_session(db: Session, user: User, session_id: UUID, revert_log: bool) -> None:
    session = (
        db.query(FocusSession)
        .filter(FocusSession.id == session_id, FocusSession.user_id == user.id)
        .with_for_update()
        .populate_existing()
        .first()
    )
    if not session:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Focus session not found")
    if revert_log and session.habit_log_id and session.logged_value:
        log = db.get(HabitLogging, session.habit_log_id)
        if log:
            _apply_log(
                db,
                user,
                HabitLogPostRequest(
                    template_id=log.template_id,
                    value=-session.logged_value,
                    date=log.date,
                    mode=LogMode.INCREMENT,
                ),
            )
    revoke(db, user, RewardSource.FOCUS_SESSION, str(session.id))
    db.delete(session)
    db.commit()


def _zone(user: User) -> ZoneInfo:
    try:
        return ZoneInfo(user.timezone or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def focus_stats(db: Session, user: User, from_date: date | None, to_date: date | None) -> dict:
    zone = _zone(user)
    local_day = func.date(func.timezone(zone.key, FocusSession.ended_at))
    filters = [FocusSession.user_id == user.id, FocusSession.mode == FocusMode.FOCUS.value]
    if from_date:
        filters.append(local_day >= from_date)
    if to_date:
        filters.append(local_day <= to_date)

    by_day = (
        db.query(
            local_day.label("day"),
            func.coalesce(func.sum(FocusSession.duration_seconds), 0),
            func.count(FocusSession.id),
        )
        .filter(*filters)
        .group_by(local_day)
        .order_by(local_day)
        .all()
    )
    by_habit = (
        db.query(
            FocusSession.template_id,
            func.coalesce(func.sum(FocusSession.duration_seconds), 0),
        )
        .filter(*filters, FocusSession.template_id.isnot(None))
        .group_by(FocusSession.template_id)
        .all()
    )
    return {
        "total_seconds": sum(int(row[1]) for row in by_day),
        "sessions_count": sum(row[2] for row in by_day),
        "by_day": [{"date": row[0], "seconds": int(row[1]), "sessions": row[2]} for row in by_day],
        "by_habit": [{"template_id": row[0], "seconds": int(row[1])} for row in by_habit],
    }


def get_settings(db: Session, user: User) -> UserFocusSettings:
    db.execute(insert(UserFocusSettings).values(user_id=user.id).on_conflict_do_nothing())
    settings = db.get(UserFocusSettings, user.id)
    db.commit()
    db.refresh(settings)
    return settings


def update_settings(db: Session, user: User, request: FocusSettingsUpdate) -> UserFocusSettings:
    if request.default_template_id:
        get_user_habit(db, user.id, request.default_template_id)
    settings = get_settings(db, user)
    for field, value in request.model_dump().items():
        setattr(settings, field, value)
    db.commit()
    db.refresh(settings)
    return settings
