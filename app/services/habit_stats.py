import calendar
from datetime import date, timedelta
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.habits.habit_loggings import HabitLogging, Status
from app.models.habits.habit_templates import HabitTemplate
from app.schemas.analysis.habit_stats import HabitStatsResponse
from app.services.habits import check_habit_access
from app.utils.dates import local_today


def resolve_date_range(
    year: int | None, month: int | None, tz_name: str | None = None
) -> tuple[date, date]:
    today = local_today(tz_name)
    if year and month:
        start_date = date(year, month, 1)
        last_day = calendar.monthrange(year, month)[1]
        end_date = date(year, month, last_day)
    elif month:
        start_date = date(today.year, month, 1)
        last_day = calendar.monthrange(today.year, month)[1]
        end_date = date(today.year, month, last_day)
    elif year:
        start_date = date(year, 1, 1)
        end_date = min(date(year, 12, 31), today)
    else:
        end_date = today
        start_date = today - timedelta(days=364)
    return start_date, end_date


def build_habit_stats(
    db: Session,
    habit_id: UUID,
    user_id: UUID,
    start_date: date,
    end_date: date,
    mine: bool = False,
    is_friend: bool = False,
    tz_name: str | None = None,
) -> HabitStatsResponse:
    habit_exists = (
        db.query(HabitTemplate.id).filter(HabitTemplate.id == habit_id).first()
    )
    if not habit_exists:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Habit not found")

    check_habit_access(db, user_id, habit_id, mine=mine, is_friend=is_friend)

    logs: list[tuple[date, float, Status]] = (
        db.query(HabitLogging.date, HabitLogging.value, HabitLogging.status)
        .filter(
            HabitLogging.user_id == user_id,
            HabitLogging.template_id == habit_id,
            HabitLogging.date >= start_date,
            HabitLogging.date <= end_date,
        )
        .all()
    )

    data: dict[date, float] = {}
    completed_dates: set[date] = set()
    for log_date, log_value, log_status in logs:
        data[log_date] = round(float(log_value), 2) if log_value is not None else 0.0
        if log_status == Status.COMPLETE:
            completed_dates.add(log_date)

    total_count = len(completed_dates)

    streak = 0
    check = local_today(tz_name)
    if check not in completed_dates:
        check -= timedelta(days=1)
    while check >= start_date and check in completed_dates:
        streak += 1
        check -= timedelta(days=1)

    return HabitStatsResponse(
        habit_id=habit_id,
        start_date=start_date,
        end_date=end_date,
        data=data,
        total_count=total_count,
        streak=streak,
    )
