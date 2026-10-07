from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_WINDOW_DAYS = 5
DEFAULT_TIMEZONE = "UTC"


def default_start_time() -> datetime:
    return datetime.now(UTC) - timedelta(days=DEFAULT_WINDOW_DAYS)


def default_end_time() -> datetime:
    return datetime.now(UTC)


def local_today(tz_name: str | None) -> date:
    try:
        zone = ZoneInfo(tz_name or DEFAULT_TIMEZONE)
    except (ZoneInfoNotFoundError, ValueError):
        zone = ZoneInfo(DEFAULT_TIMEZONE)
    return datetime.now(zone).date()
