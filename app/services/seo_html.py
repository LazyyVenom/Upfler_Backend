import json
import re
import threading
from html import escape
from pathlib import Path

from app.services.seo import SITE_NAME, SeoPage

JSON_LD_ID = "upfler-page-jsonld"

DEFAULT_SHELL = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width, initial-scale=1">'
    '</head><body><div id="root"></div></body></html>'
)

_HEAD_END = re.compile(r"</head\s*>", re.I)
_TAG = re.compile(r"[ \t]*<(meta|link)\b[^>]*>[ \t]*(?:\r?\n)?", re.I)
_TITLE = re.compile(r"[ \t]*<title\b[^>]*>.*?</title\s*>[ \t]*(?:\r?\n)?", re.I | re.S)
_SCRIPT = re.compile(r"[ \t]*<script\b([^>]*)>.*?</script\s*>[ \t]*(?:\r?\n)?", re.I | re.S)
_ATTR = re.compile(r"""([^\s=/>"']+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>"']+))""")
_ROOT = re.compile(r"<div\b[^>]*\bid\s*=\s*[\"']?root[\"']?[^>]*>", re.I)

_cache: dict[str, tuple[int, int, str]] = {}
_lock = threading.Lock()


def load_shell(path: Path) -> str:
    try:
        stat = path.stat()
    except OSError:
        return DEFAULT_SHELL
    key = str(path)
    cached = _cache.get(key)
    if cached and cached[0] == stat.st_mtime_ns and cached[1] == stat.st_size:
        return cached[2]
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return DEFAULT_SHELL
    with _lock:
        _cache[key] = (stat.st_mtime_ns, stat.st_size, text)
    return text


def _attributes(tag: str) -> dict[str, str]:
    return {
        match.group(1).lower(): next(
            (value for value in match.group(2, 3, 4) if value is not None), ""
        )
        for match in _ATTR.finditer(tag)
    }


def _is_managed(tag_name: str, attrs: dict[str, str], robots_only: bool) -> bool:
    name = attrs.get("name", "").strip().lower()
    if robots_only:
        return tag_name == "meta" and name == "robots"
    if tag_name == "link":
        return "canonical" in attrs.get("rel", "").lower().split()
    prop = attrs.get("property", "").strip().lower()
    return (
        name in {"description", "robots"}
        or name.startswith("twitter:")
        or name.startswith("og:")
        or prop.startswith("og:")
    )


def _strip_head(head: str, robots_only: bool) -> str:
    def drop_tag(match: re.Match) -> str:
        tag_name = match.group(1).lower()
        return "" if _is_managed(tag_name, _attributes(match.group(0)), robots_only) else match[0]

    head = _TAG.sub(drop_tag, head)
    if robots_only:
        return head

    def drop_ld_json(match: re.Match) -> str:
        script_type = _attributes(match.group(1)).get("type", "").strip().lower()
        return "" if script_type == "application/ld+json" else match.group(0)

    head = _SCRIPT.sub(drop_ld_json, head)
    return _TITLE.sub("", head)


def _split(shell: str) -> tuple[str, str]:
    match = _HEAD_END.search(shell)
    if match is None:
        shell = DEFAULT_SHELL
        match = _HEAD_END.search(shell)
    return shell[: match.start()], shell[match.start() :]


def json_ld(data: dict) -> str:
    cleaned = {key: value for key, value in data.items() if value is not None}
    text = json.dumps(cleaned, ensure_ascii=False, separators=(",", ":"))
    for raw, safe in (
        ("&", "\\u0026"),
        ("<", "\\u003c"),
        (">", "\\u003e"),
        (" ", "\\u2028"),
        (" ", "\\u2029"),
    ):
        text = text.replace(raw, safe)
    return text


def _meta_tags(page: SeoPage) -> str:
    title = escape(page.title)
    description = escape(page.description)
    url = escape(page.url)
    image = escape(page.image)
    tags = "\n".join(
        (
            f"<title>{title}</title>",
            f'<meta name="description" content="{description}">',
            f'<link rel="canonical" href="{url}">',
            f'<meta property="og:site_name" content="{SITE_NAME}">',
            f'<meta property="og:type" content="{escape(page.og_type)}">',
            f'<meta property="og:title" content="{title}">',
            f'<meta property="og:description" content="{description}">',
            f'<meta property="og:url" content="{url}">',
            f'<meta property="og:image" content="{image}">',
            '<meta name="twitter:card" content="summary">',
            f'<meta name="twitter:title" content="{title}">',
            f'<meta name="twitter:description" content="{description}">',
            f'<meta name="twitter:image" content="{image}">',
            f'<script type="application/ld+json" id="{JSON_LD_ID}">{json_ld(page.json_ld)}</script>',
        )
    )
    if page.robots:
        tags += f'\n<meta name="robots" content="{escape(page.robots)}">'
    return tags


def _with_root(body: str, content: str) -> str:
    match = _ROOT.search(body)
    if match is None:
        return body
    return body[: match.end()] + content + body[match.end() :]


def render_page(shell: str, page: SeoPage) -> str:
    head, rest = _split(shell)
    head = _strip_head(head, robots_only=False)
    return head + _meta_tags(page) + "\n" + _with_root(rest, f"<main data-seo-fallback>{page.body}</main>")


def render_not_found(shell: str) -> str:
    head, rest = _split(shell)
    head = _strip_head(head, robots_only=True)
    return head + '<meta name="robots" content="noindex">\n' + rest
