from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo, available_timezones

DEFAULT_WINDOW_DAYS = 5
DEFAULT_TIMEZONE = "UTC"
VALID_TIMEZONES = frozenset(available_timezones() - {"Factory", "localtime", "posixrules"})

TIMEZONE_ALIASES: dict[str, str] = {
    "Africa/Asmera": "Africa/Asmara",
    "Africa/Timbuktu": "Africa/Bamako",
    "America/Buenos_Aires": "America/Argentina/Buenos_Aires",
    "America/Catamarca": "America/Argentina/Catamarca",
    "America/Cordoba": "America/Argentina/Cordoba",
    "America/Godthab": "America/Nuuk",
    "America/Indianapolis": "America/Indiana/Indianapolis",
    "America/Jujuy": "America/Argentina/Jujuy",
    "America/Louisville": "America/Kentucky/Louisville",
    "America/Mendoza": "America/Argentina/Mendoza",
    "America/Montreal": "America/Toronto",
    "America/Nipigon": "America/Toronto",
    "America/Pangnirtung": "America/Iqaluit",
    "America/Rainy_River": "America/Winnipeg",
    "America/Thunder_Bay": "America/Toronto",
    "America/Yellowknife": "America/Edmonton",
    "Asia/Ashkhabad": "Asia/Ashgabat",
    "Asia/Calcutta": "Asia/Kolkata",
    "Asia/Chongqing": "Asia/Shanghai",
    "Asia/Dacca": "Asia/Dhaka",
    "Asia/Harbin": "Asia/Shanghai",
    "Asia/Kashgar": "Asia/Urumqi",
    "Asia/Katmandu": "Asia/Kathmandu",
    "Asia/Macao": "Asia/Macau",
    "Asia/Rangoon": "Asia/Yangon",
    "Asia/Saigon": "Asia/Ho_Chi_Minh",
    "Asia/Tel_Aviv": "Asia/Jerusalem",
    "Asia/Thimbu": "Asia/Thimphu",
    "Asia/Ulan_Bator": "Asia/Ulaanbaatar",
    "Atlantic/Faeroe": "Atlantic/Faroe",
    "Australia/Currie": "Australia/Hobart",
    "Etc/GMT": "UTC",
    "Etc/UTC": "UTC",
    "Europe/Kiev": "Europe/Kyiv",
    "Europe/Uzhgorod": "Europe/Kyiv",
    "Europe/Zaporozhye": "Europe/Kyiv",
    "GMT": "UTC",
    "Pacific/Enderbury": "Pacific/Kanton",
    "Pacific/Ponape": "Pacific/Pohnpei",
    "Pacific/Truk": "Pacific/Chuuk",
    "US/Alaska": "America/Anchorage",
    "US/Central": "America/Chicago",
    "US/Eastern": "America/New_York",
    "US/Hawaii": "Pacific/Honolulu",
    "US/Mountain": "America/Denver",
    "US/Pacific": "America/Los_Angeles",
}


def canonicalize_timezone(tz_name: str) -> str:
    resolved = TIMEZONE_ALIASES.get(tz_name, tz_name)
    return resolved if resolved in VALID_TIMEZONES else tz_name


def default_start_time() -> datetime:
    return datetime.now(UTC) - timedelta(days=DEFAULT_WINDOW_DAYS)


def default_end_time() -> datetime:
    return datetime.now(UTC)


def resolve_zone(tz_name: str | None) -> ZoneInfo:
    if tz_name:
        canonical = canonicalize_timezone(tz_name)
        if canonical in VALID_TIMEZONES:
            return ZoneInfo(canonical)
    return ZoneInfo(DEFAULT_TIMEZONE)


def utc_today() -> date:
    return datetime.now(UTC).date()


def local_today(tz_name: str | None) -> date:
    return datetime.now(resolve_zone(tz_name)).date()


def to_local_date(moment: datetime, tz_name: str | None) -> date:
    return moment.astimezone(resolve_zone(tz_name)).date()
