from datetime import UTC, datetime, timedelta

DEFAULT_WINDOW_DAYS = 5


def default_start_time() -> datetime:
    return datetime.now(UTC) - timedelta(days=DEFAULT_WINDOW_DAYS)


def default_end_time() -> datetime:
    return datetime.now(UTC)
