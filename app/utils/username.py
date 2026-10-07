import re
import secrets
import string
from typing import Annotated

from pydantic import AfterValidator, BeforeValidator, Field

ALLOWED_CHARS = string.ascii_lowercase + string.digits + "_"
USERNAME_MIN_LENGTH = 3
USERNAME_MAX_LENGTH = 25
RESERVED_USERNAMES = frozenset({"me", "suggested", "profile", "interests"})
DELETED_USERNAME_PREFIX = "deleted_"


def is_reserved_username(value: str) -> bool:
    return value in RESERVED_USERNAMES or value.startswith(DELETED_USERNAME_PREFIX)


def _reject_reserved(value: str) -> str:
    if is_reserved_username(value):
        raise ValueError("Username is reserved")
    return value


UsernameStr = Annotated[
    str,
    BeforeValidator(lambda v: v.lower().strip() if isinstance(v, str) else v),
    Field(
        min_length=USERNAME_MIN_LENGTH,
        max_length=USERNAME_MAX_LENGTH,
        pattern=r"^[a-z0-9_]+$",
    ),
    AfterValidator(_reject_reserved),
]


def sanitize(value: str) -> str:
    return re.sub(r"[^a-z0-9_]", "", value.lower())


def generate_username(first_name: str, last_name: str) -> str:
    separator = "_" if secrets.randbelow(2) else ""
    base = sanitize(f"{first_name}{separator}{last_name}")
    suffix = str(secrets.randbelow(9999) + 1)
    base = base[: USERNAME_MAX_LENGTH - len(suffix)]
    return f"{base}{suffix}"


def random_username() -> str:
    length = secrets.randbelow(5) + 8
    body = "".join(secrets.choice(ALLOWED_CHARS) for _ in range(length - 1))
    return f"u{body}"
