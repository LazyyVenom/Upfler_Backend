import json
import math
import re

from fastapi import HTTPException, Request, status

MAX_PAGE = 10_000
NUL = "\x00"
_UNSIGNED_INTEGER = re.compile(r"\s*\+?\d+\s*", re.ASCII)
_SURROGATE_ESCAPE = re.compile(rb"\\u[dD][89a-fA-F]")


def _is_bad_string(value: str) -> bool:
    if NUL in value:
        return True
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return True
    return False


def _contains_bad_string(value) -> bool:
    if isinstance(value, str):
        return _is_bad_string(value)
    if isinstance(value, dict):
        return any(_contains_bad_string(k) or _contains_bad_string(v) for k, v in value.items())
    if isinstance(value, list):
        return any(_contains_bad_string(item) for item in value)
    return False


def _reject(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail)


def _page_too_large(page: str) -> bool:
    if not _UNSIGNED_INTEGER.fullmatch(page):
        return False
    digits = page.strip().lstrip("+").lstrip("0")
    return len(digits) > len(str(MAX_PAGE)) or int(digits or "0") > MAX_PAGE


def is_json_content_type(header: str) -> bool:
    media_type = header.split(";", 1)[0].strip().lower()
    if not media_type:
        return True
    return media_type == "application/json" or (
        media_type.startswith("application/") and media_type.endswith("+json")
    )


async def reject_unsafe_input(request: Request) -> None:
    if NUL in request.scope.get("path", ""):
        raise _reject("Request path contains invalid characters")

    for key, value in request.query_params.multi_items():
        if NUL in key or NUL in value:
            raise _reject("Query parameters contain invalid characters")

    page = request.query_params.get("page")
    if page is not None and _page_too_large(page):
        raise _reject(f"page must be at most {MAX_PAGE}")

    if not is_json_content_type(request.headers.get("content-type", "")):
        return
    body = await request.body()
    if b"\x00" in body:
        raise _reject("Request body contains invalid characters")
    if b"\\u0000" in body or _SURROGATE_ESCAPE.search(body):
        try:
            parsed = json.loads(body)
        except (ValueError, RecursionError):
            return
        if _contains_bad_string(parsed):
            raise _reject("Request body contains invalid characters")


def json_safe(value):
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, bytes):
        return value.decode(errors="replace")
    if isinstance(value, dict):
        return {str(json_safe(k)): json_safe(v) for k, v in value.items()}
    if isinstance(value, list | tuple | set):
        return [json_safe(item) for item in value]
    if isinstance(value, str | int | float | bool) or value is None:
        return value
    return str(value)
