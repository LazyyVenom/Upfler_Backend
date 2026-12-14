from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.enums import TargetType
from app.models.habits.habit_loggings import HabitLogging
from app.models.habits.user_habits import UserHabit
from app.models.users import User
from app.utils.dates import resolve_zone

STREAK_LOG_GRACE_DAYS = 2


def period_start(day: date, target_type: TargetType) -> date:
    if target_type == TargetType.WEEKLY:
        return day - timedelta(days=day.weekday())
    if target_type == TargetType.MONTHLY:
        return day.replace(day=1)
    return day


def previous_period(start: date, target_type: TargetType) -> date:
    if target_type == TargetType.WEEKLY:
        return start - timedelta(days=7)
    if target_type == TargetType.MONTHLY:
        return (start - timedelta(days=1)).replace(day=1)
    return start - timedelta(days=1)


def current_run(completed: set[date], today: date, target_type: TargetType) -> int:
    cursor = period_start(today, target_type)
    if cursor not in completed:
        cursor = previous_period(cursor, target_type)
    count = 0
    while cursor in completed:
        count += 1
        cursor = previous_period(cursor, target_type)
    return count


def longest_run(completed: set[date], target_type: TargetType) -> int:
    best = 0
    for start in completed:
        if previous_period(start, target_type) in completed:
            continue
        length = 0
        cursor = start
        while cursor in completed:
            length += 1
            cursor = next_period(cursor, target_type)
        best = max(best, length)
    return best


def next_period(start: date, target_type: TargetType) -> date:
    if target_type == TargetType.WEEKLY:
        return start + timedelta(days=7)
    if target_type == TargetType.MONTHLY:
        return (start.replace(day=28) + timedelta(days=4)).replace(day=1)
    return start + timedelta(days=1)


def effective_streak(
    current: int, last_completed_period: date | None, today: date, target_type: TargetType
) -> int:
    if not last_completed_period:
        return 0
    this_period = period_start(today, target_type)
    if last_completed_period in (this_period, previous_period(this_period, target_type)):
        return current
    return 0


def timely_log_clause(zone: str):
    logged_on = func.date(func.timezone(zone, HabitLogging.created_at))
    return logged_on - HabitLogging.date <= STREAK_LOG_GRACE_DAYS


def completed_periods(db: Session, user_habit: UserHabit) -> set[date]:
    timezone = db.query(User.timezone).filter(User.id == user_habit.user_id).scalar()
    rows = (
        db.query(HabitLogging.date, func.sum(HabitLogging.value))
        .filter(
            HabitLogging.user_id == user_habit.user_id,
            HabitLogging.template_id == user_habit.template_id,
            timely_log_clause(resolve_zone(timezone).key),
        )
        .group_by(HabitLogging.date)
        .all()
    )
    totals: dict[date, float] = defaultdict(float)
    for log_date, value in rows:
        totals[period_start(log_date, user_habit.target_type)] += value or 0
    return {start for start, total in totals.items() if total >= user_habit.target_value}


def recompute_streak(db: Session, user_habit: UserHabit, today: date) -> None:
    periods = completed_periods(db, user_habit)
    current = current_run(periods, today, user_habit.target_type)
    user_habit.current_streak_count = current
    user_habit.longest_streak_count = max(
        user_habit.longest_streak_count or 0, longest_run(periods, user_habit.target_type)
    )
    user_habit.last_completed_period = max(periods) if periods else None
    user_habit.current_streak_start_date = None
    if current:
        cursor = user_habit.last_completed_period
        for _ in range(current - 1):
            cursor = previous_period(cursor, user_habit.target_type)
        user_habit.current_streak_start_date = cursor
    user_habit.last_logged_date = (
        db.query(func.max(HabitLogging.date))
        .filter(
            HabitLogging.user_id == user_habit.user_id,
            HabitLogging.template_id == user_habit.template_id,
        )
        .scalar()
    )
