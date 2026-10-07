from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo, available_timezones

DEFAULT_WINDOW_DAYS = 5
DEFAULT_TIMEZONE = "UTC"
VALID_TIMEZONES = frozenset(available_timezones() - {"Factory", "localtime", "posixrules"})


def default_start_time() -> datetime:
    return datetime.now(UTC) - timedelta(days=DEFAULT_WINDOW_DAYS)


def default_end_time() -> datetime:
    return datetime.now(UTC)


def resolve_zone(tz_name: str | None) -> ZoneInfo:
    if tz_name in VALID_TIMEZONES:
        return ZoneInfo(tz_name)
    return ZoneInfo(DEFAULT_TIMEZONE)


def utc_today() -> date:
    return datetime.now(UTC).date()


def local_today(tz_name: str | None) -> date:
    return datetime.now(resolve_zone(tz_name)).date()


def to_local_date(moment: datetime, tz_name: str | None) -> date:
    return moment.astimezone(resolve_zone(tz_name)).date()
