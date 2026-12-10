import calendar
from datetime import date, timedelta
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.enums import TargetType
from app.models.habits.habit_loggings import HabitLogging, Status
from app.models.habits.habit_templates import HabitTemplate
from app.models.habits.user_habits import UserHabit
from app.models.units import Unit
from app.models.users import User
from app.schemas.analysis.habit_stats import (
    DayStat,
    HabitOverviewResponse,
    HabitStatsResponse,
    OverviewDailySummary,
    OverviewDay,
    OverviewHabit,
    OverviewToday,
)
from app.services.habits import check_habit_access
from app.services.streaks import effective_streak, next_period, period_start
from app.utils.dates import local_today, to_local_date


def resolve_date_range(
    year: int | None, month: int | None, tz_name: str | None = None
) -> tuple[date, date]:
    today = local_today(tz_name)
    if year and month:
        start_date = date(year, month, 1)
        last_day = calendar.monthrange(year, month)[1]
        end_date = min(date(year, month, last_day), today)
    elif month:
        start_date = date(today.year, month, 1)
        last_day = calendar.monthrange(today.year, month)[1]
        end_date = min(date(today.year, month, last_day), today)
    elif year:
        start_date = date(year, 1, 1)
        end_date = min(date(year, 12, 31), today)
    else:
        end_date = today
        start_date = today - timedelta(days=364)
    if start_date > today:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Requested period is in the future"
        )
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
    habit_exists = db.query(HabitTemplate.id).filter(HabitTemplate.id == habit_id).first()
    if not habit_exists:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Habit not found")

    user_habit = check_habit_access(db, user_id, habit_id, mine=mine, is_friend=is_friend)
    unit_abbreviation = (
        db.query(Unit.abbreviation)
        .join(HabitTemplate, HabitTemplate.unit_id == Unit.id)
        .filter(HabitTemplate.id == habit_id)
        .scalar()
    )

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
    days: dict[date, DayStat] = {}
    completed_dates: set[date] = set()
    for log_date, log_value, log_status in logs:
        value = round(float(log_value), 2) if log_value is not None else 0.0
        data[log_date] = value
        days[log_date] = DayStat(value=value, status=log_status.value)
        if log_status == Status.COMPLETE:
            completed_dates.add(log_date)

    target_type = user_habit.target_type or TargetType.DAILY
    total_count = len({period_start(day, target_type) for day in completed_dates})

    today = local_today(tz_name)
    streak = effective_streak(
        user_habit.current_streak_count,
        user_habit.last_completed_period,
        today,
        user_habit.target_type,
    )

    first_day = start_date
    if user_habit.created_at:
        first_day = max(start_date, to_local_date(user_habit.created_at, tz_name))
    elapsed_periods = 0
    cursor = period_start(first_day, target_type)
    while cursor <= end_date:
        elapsed_periods += 1
        cursor = next_period(cursor, target_type)
    completion_rate = min(total_count / max(elapsed_periods, 1), 1.0)

    return HabitStatsResponse(
        habit_id=habit_id,
        start_date=start_date,
        end_date=end_date,
        data=data,
        days=days,
        total_count=total_count,
        streak=streak,
        longest_streak=user_habit.longest_streak_count or 0,
        completion_rate=round(completion_rate, 4),
        target_value=user_habit.target_value,
        target_type=user_habit.target_type,
        unit_abbreviation=unit_abbreviation,
    )


def build_overview(db: Session, user: User, days: int) -> HabitOverviewResponse:
    today = local_today(user.timezone)
    start_date = today - timedelta(days=days - 1)
    dates = [start_date + timedelta(days=offset) for offset in range(days)]

    rows = (
        db.query(UserHabit, HabitTemplate.name, Unit.abbreviation)
        .join(HabitTemplate, HabitTemplate.id == UserHabit.template_id)
        .join(Unit, Unit.id == HabitTemplate.unit_id)
        .filter(UserHabit.user_id == user.id, UserHabit.is_active.is_(True))
        .order_by(UserHabit.created_at, HabitTemplate.name)
        .all()
    )

    logs_by_template: dict[UUID, dict[date, tuple[float, Status]]] = {}
    completed_periods: dict[UUID, set[date]] = {}
    if rows:
        logs = (
            db.query(
                HabitLogging.template_id,
                HabitLogging.date,
                HabitLogging.value,
                HabitLogging.status,
            )
            .filter(
                HabitLogging.user_id == user.id,
                HabitLogging.template_id.in_([row[0].template_id for row in rows]),
                HabitLogging.date
                >= min(
                    period_start(start_date, TargetType.WEEKLY),
                    period_start(start_date, TargetType.MONTHLY),
                ),
                HabitLogging.date <= today,
            )
            .all()
        )
        target_types = {row[0].template_id: row[0].target_type for row in rows}
        for template_id, log_date, value, log_status in logs:
            if log_status == Status.COMPLETE:
                completed_periods.setdefault(template_id, set()).add(
                    period_start(log_date, target_types[template_id])
                )
            if log_date < start_date:
                continue
            logs_by_template.setdefault(template_id, {})[log_date] = (
                round(float(value), 2) if value is not None else 0.0,
                log_status,
            )

    habits: list[OverviewHabit] = []
    completed_per_day: dict[date, int] = dict.fromkeys(dates, 0)
    completed_today = 0
    for user_habit, name, abbreviation in rows:
        template_logs = logs_by_template.get(user_habit.template_id, {})
        habit_periods = completed_periods.get(user_habit.template_id, set())
        if period_start(today, user_habit.target_type) in habit_periods:
            completed_today += 1
        cells: list[OverviewDay] = []
        for day in dates:
            value, log_status = template_logs.get(day, (0.0, Status.INCOMPLETE))
            if log_status == Status.COMPLETE:
                completed_per_day[day] += 1
            cells.append(OverviewDay(date=day, value=value, status=log_status.value))
        habits.append(
            OverviewHabit(
                template_id=user_habit.template_id,
                name=name,
                unit_abbreviation=abbreviation,
                target_value=user_habit.target_value,
                target_type=user_habit.target_type,
                streak=effective_streak(
                    user_habit.current_streak_count,
                    user_habit.last_completed_period,
                    today,
                    user_habit.target_type,
                ),
                longest_streak=user_habit.longest_streak_count or 0,
                days=cells,
            )
        )

    total = len(habits)
    daily_summary = [
        OverviewDailySummary(
            date=day,
            completed_count=completed_per_day[day],
            total_habits=total,
            percentage=round(100 * completed_per_day[day] / total) if total else 0,
        )
        for day in dates
    ]
    return HabitOverviewResponse(
        start_date=start_date,
        end_date=today,
        habits=habits,
        daily_summary=daily_summary,
        today=OverviewToday(
            completed=completed_today,
            total=total,
            rate=completed_today / total if total else 0.0,
        ),
    )
