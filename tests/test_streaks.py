from datetime import date
from zoneinfo import ZoneInfo

from app.models.enums import TargetType
from app.services.streaks import current_run, effective_streak, longest_run, period_start
from app.utils.dates import local_today


def d(day):
    return date(2026, 10, day)


def test_daily_run_counts_back_from_today():
    assert current_run({d(6), d(7), d(8)}, d(8), TargetType.DAILY) == 3


def test_daily_run_survives_today_not_logged_yet():
    assert current_run({d(6), d(7)}, d(8), TargetType.DAILY) == 2


def test_daily_run_breaks_on_gap():
    assert current_run({d(4), d(6), d(7)}, d(8), TargetType.DAILY) == 2


def test_weekly_periods_use_monday():
    assert period_start(date(2026, 10, 8), TargetType.WEEKLY) == date(2026, 10, 5)


def test_weekly_run():
    weeks = {date(2026, 9, 21), date(2026, 9, 28), date(2026, 10, 5)}
    assert current_run(weeks, date(2026, 10, 8), TargetType.WEEKLY) == 3


def test_monthly_run_crosses_year():
    months = {date(2025, 12, 1), date(2026, 1, 1)}
    assert current_run(months, date(2026, 1, 15), TargetType.MONTHLY) == 2


def test_longest_run():
    assert longest_run({d(1), d(2), d(3), d(6), d(7)}, TargetType.DAILY) == 3


def test_effective_streak_zero_when_stale():
    assert effective_streak(5, d(5), d(8), TargetType.DAILY) == 0
    assert effective_streak(5, d(7), d(8), TargetType.DAILY) == 5


def test_local_today_uses_user_timezone(frozen_now):
    assert local_today("Asia/Kolkata") == frozen_now.astimezone(ZoneInfo("Asia/Kolkata")).date()
    assert local_today("Pacific/Kiritimati") == (
        frozen_now.astimezone(ZoneInfo("Pacific/Kiritimati")).date()
    )
    assert local_today(None) == frozen_now.date()
    assert local_today("Not/AZone") == frozen_now.date()
