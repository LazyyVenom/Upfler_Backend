import re

from app.utils.username import USERNAME_MAX_LENGTH, USERNAME_MIN_LENGTH

MAX_MENTIONS = 10

_FENCED_CODE = re.compile(r"(```|~~~).*?(?:\1|\Z)", re.DOTALL)
_INLINE_CODE = re.compile(r"`[^`\n]*`")
_MENTION = re.compile(
    rf"(?<![A-Za-z0-9_@])@([A-Za-z0-9_]{{{USERNAME_MIN_LENGTH},{USERNAME_MAX_LENGTH}}})"
    r"(?![A-Za-z0-9_])"
)


def extract_mentions(text: str | None) -> list[str]:
    if not text:
        return []
    stripped = _INLINE_CODE.sub(" ", _FENCED_CODE.sub(" ", text))
    handles: list[str] = []
    for match in _MENTION.finditer(stripped):
        handle = match.group(1).lower()
        if handle not in handles:
            handles.append(handle)
            if len(handles) == MAX_MENTIONS:
                break
    return handles
