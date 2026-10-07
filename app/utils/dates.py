from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_WINDOW_DAYS = 5
DEFAULT_TIMEZONE = "UTC"


def default_start_time() -> datetime:
    return datetime.now(UTC) - timedelta(days=DEFAULT_WINDOW_DAYS)


def default_end_time() -> datetime:
    return datetime.now(UTC)


def resolve_zone(tz_name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(tz_name or DEFAULT_TIMEZONE)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo(DEFAULT_TIMEZONE)


def local_today(tz_name: str | None) -> date:
    return datetime.now(resolve_zone(tz_name)).date()


def to_local_date(moment: datetime, tz_name: str | None) -> date:
    return moment.astimezone(resolve_zone(tz_name)).date()
