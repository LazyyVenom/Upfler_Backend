import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from html import escape
from urllib.parse import quote
from uuid import UUID
from xml.sax.saxutils import escape as xml_escape

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.models.categories import Category
from app.models.enums import PublishingType, TargetType
from app.models.habits.habit_templates import HabitTemplate
from app.models.habits.user_habits import UserHabit
from app.models.learnings import Learning
from app.models.levels import Level
from app.models.posts import Post
from app.models.units import Unit
from app.models.users import User
from app.services.learnings import get_learning_detail
from app.services.post_visibility import visible_post_clause
from app.services.streaks import effective_streak
from app.services.visibility import active_user_clause
from app.utils.dates import local_today

SITE_URL = "https://upfler.com"
DEFAULT_IMAGE = f"{SITE_URL}/icon-light-1024.png"
SITE_NAME = "Upfler"
SITEMAP_LIMIT = 50_000
DESCRIPTION_LIMIT = 160
PROFILE_HABIT_LIMIT = 20
SITEMAP_NAMESPACE = "http://www.sitemaps.org/schemas/sitemap/0.9"
SITEMAP_TTL_SECONDS = 3600
PLAIN_TEXT_INPUT_LIMIT = 2000

PERIOD_LABELS = {
    TargetType.DAILY: "a day",
    TargetType.WEEKLY: "a week",
    TargetType.MONTHLY: "a month",
}

_USERNAME = r"(?P<username>[A-Za-z0-9_]{1,64})"
_UUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
ROUTES = (
    ("user_habit", re.compile(rf"u/{_USERNAME}/h/(?P<id>{_UUID})")),
    ("user_list", re.compile(rf"u/{_USERNAME}/(?P<list>followers|following)")),
    ("user", re.compile(rf"u/{_USERNAME}")),
    ("template", re.compile(rf"habits/(?P<id>{_UUID})")),
    ("post", re.compile(rf"p/(?P<id>{_UUID})")),
    ("learning", re.compile(rf"l/(?P<id>{_UUID})")),
)

_FENCE = re.compile(r"```[^\n]*\n?|~~~[^\n]*\n?")
_INLINE_CODE = re.compile(r"`([^`]*)`")
_IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_HEADING = re.compile(r"(?m)^[ \t]{0,3}#{1,6}[ \t]*")
_QUOTE = re.compile(r"(?m)^[ \t]*>[ \t]?")
_LIST = re.compile(r"(?m)^[ \t]*(?:[-*+]|\d+[.)])[ \t]+")
_RULE = re.compile(r"(?m)^[ \t]*(?:[-*_][ \t]*){3,}$")
_STARS = re.compile(r"(\*\*|\*|~~)(?=\S)(.+?)(?<=\S)\1")
_UNDERSCORES = re.compile(r"(?<!\w)(__|_)(?=\S)(.+?)(?<=\S)\1(?!\w)")
_WHITESPACE = re.compile(r"\s+")


@dataclass
class SeoPage:
    path: str
    title: str
    description: str
    og_type: str
    json_ld: dict
    body: str
    image: str = DEFAULT_IMAGE
    robots: str | None = None

    @property
    def url(self) -> str:
        return f"{SITE_URL}/{self.path}"


def plain_text(value: str | None) -> str:
    text = (value or "")[:PLAIN_TEXT_INPUT_LIMIT]
    text = _FENCE.sub(" ", text)
    text = _INLINE_CODE.sub(r"\1", text)
    text = _IMAGE.sub(r"\1", text)
    text = _LINK.sub(r"\1", text)
    text = _RULE.sub(" ", text)
    text = _HEADING.sub("", text)
    text = _QUOTE.sub("", text)
    text = _LIST.sub("", text)
    text = _STARS.sub(r"\2", text)
    text = _UNDERSCORES.sub(r"\2", text)
    return _WHITESPACE.sub(" ", text).strip()


def truncate(text: str, limit: int = DESCRIPTION_LIMIT) -> str:
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    space = cut.rfind(" ")
    if space > limit // 2:
        cut = cut[:space]
    return cut.rstrip(" ,.;:-") + "…"


def image_url(avatar_url: str | None) -> str:
    if avatar_url and avatar_url.startswith("https://") and len(avatar_url) <= 2048:
        return avatar_url
    return DEFAULT_IMAGE


def format_number(value: float | None) -> str:
    return f"{value or 0:g}"


def person(user: User) -> dict:
    return {
        "@type": "Person",
        "name": user.name,
        "alternateName": f"@{user.username}",
        "url": f"{SITE_URL}/u/{quote(user.username)}",
    }


def _avatar(user: User) -> str | None:
    avatar = user.user_avatar
    return avatar.svg_data if avatar else None


def _active_user(db: Session, username: str) -> User | None:
    return (
        db.query(User)
        .options(joinedload(User.user_avatar))
        .filter(User.username == username, active_user_clause())
        .first()
    )


def _level_name(db: Session, xp: int | None) -> str | None:
    level = (
        db.query(Level.level_number, Level.name)
        .filter(Level.required_xp <= (xp or 0))
        .order_by(Level.required_xp.desc())
        .first()
    )
    if level is None:
        return None
    return f"Level {level.level_number} · {level.name}"


def _public_habits(db: Session, user: User) -> list[dict]:
    rows = (
        db.query(
            HabitTemplate.id,
            HabitTemplate.name,
            UserHabit.current_streak_count,
            UserHabit.last_completed_period,
            UserHabit.target_type,
        )
        .join(HabitTemplate, HabitTemplate.id == UserHabit.template_id)
        .filter(
            UserHabit.user_id == user.id,
            UserHabit.publishing_type == PublishingType.PUBLIC,
        )
        .order_by(UserHabit.current_streak_count.desc(), HabitTemplate.name)
        .limit(PROFILE_HABIT_LIMIT)
        .all()
    )
    today = local_today(user.timezone)
    return [
        {
            "id": row.id,
            "name": row.name,
            "streak": effective_streak(
                row.current_streak_count or 0,
                row.last_completed_period,
                today,
                row.target_type or TargetType.DAILY,
            ),
        }
        for row in rows
    ]


def _user_page(db: Session, username: str) -> SeoPage | None:
    user = _active_user(db, username)
    if user is None:
        return None
    path = f"u/{user.username}"
    habits = _public_habits(db, user)
    level = _level_name(db, user.xp_points)
    bio = plain_text(user.bio)
    description = truncate(bio or f"{user.name} (@{user.username}) is building habits on Upfler.")
    best_streak = max((habit["streak"] for habit in habits), default=0)

    parts = [f"<h1>{escape(user.name)}</h1>", f"<p>@{escape(user.username)}</p>"]
    if bio:
        parts.append(f"<p>{escape(bio)}</p>")
    stats = [item for item in (level, f"Top streak: {best_streak}" if habits else None) if item]
    if stats:
        parts.append(f"<p>{escape(' · '.join(stats))}</p>")
    if habits:
        items = "".join(
            f"<li>{escape(habit['name'])} (streak: {habit['streak']})</li>" for habit in habits
        )
        parts.append(f"<h2>Habits</h2><ul>{items}</ul>")

    url = f"{SITE_URL}/{path}"
    image = image_url(_avatar(user))
    entity = person(user) | {"image": image}
    if bio:
        entity["description"] = truncate(bio, 500)
    return SeoPage(
        path=path,
        title=f"{user.name} (@{user.username}) · {SITE_NAME}",
        description=description,
        og_type="profile",
        image=image,
        json_ld={
            "@context": "https://schema.org",
            "@type": "ProfilePage",
            "url": url,
            "name": f"{user.name} on {SITE_NAME}",
            "dateModified": _iso(user.updated_at),
            "mainEntity": entity,
        },
        body="".join(parts),
    )


def _user_list_page(db: Session, username: str, kind: str) -> SeoPage | None:
    page = _user_page(db, username)
    if page is None:
        return None
    page.path = f"{page.path}/{kind}"
    page.title = f"{kind.title()} · {page.title}"
    page.robots = "noindex,follow"
    page.json_ld = page.json_ld | {"url": page.url}
    return page


def _user_habit_page(db: Session, username: str, template_id: UUID) -> SeoPage | None:
    user = _active_user(db, username)
    if user is None:
        return None
    row = (
        db.query(
            HabitTemplate.name,
            UserHabit.target_value,
            UserHabit.target_type,
            UserHabit.current_streak_count,
            UserHabit.longest_streak_count,
            UserHabit.last_completed_period,
            Unit.name.label("unit_name"),
        )
        .join(HabitTemplate, HabitTemplate.id == UserHabit.template_id)
        .outerjoin(Unit, Unit.id == HabitTemplate.unit_id)
        .filter(
            UserHabit.user_id == user.id,
            UserHabit.template_id == template_id,
            UserHabit.publishing_type == PublishingType.PUBLIC,
        )
        .first()
    )
    if row is None:
        return None
    target_type = row.target_type or TargetType.DAILY
    streak = effective_streak(
        row.current_streak_count or 0,
        row.last_completed_period,
        local_today(user.timezone),
        target_type,
    )
    goal = " ".join(
        item
        for item in (format_number(row.target_value), row.unit_name, PERIOD_LABELS[target_type])
        if item
    )
    description = truncate(
        f"{user.name} (@{user.username}) tracks {row.name} on Upfler: goal {goal}, "
        f"current streak {streak}, best streak {row.longest_streak_count or 0}."
    )
    path = f"u/{user.username}/h/{template_id}"
    body = (
        f"<h1>{escape(row.name)}</h1>"
        f"<p>Tracked by {escape(user.name)} (@{escape(user.username)})</p>"
        f"<p>Goal: {escape(goal)}</p>"
        f"<p>Current streak: {streak} · Best streak: {row.longest_streak_count or 0}</p>"
    )
    return SeoPage(
        path=path,
        title=f"{row.name} by {user.name} (@{user.username}) · {SITE_NAME}",
        description=description,
        og_type="website",
        image=image_url(_avatar(user)),
        json_ld={
            "@context": "https://schema.org",
            "@type": "WebPage",
            "url": f"{SITE_URL}/{path}",
            "name": f"{row.name} by {user.name}",
            "description": description,
            "author": person(user),
        },
        body=body,
    )


def _template_page(db: Session, template_id: UUID) -> SeoPage | None:
    row = (
        db.query(
            HabitTemplate.name,
            Category.name.label("category_name"),
            Unit.name.label("unit_name"),
        )
        .join(Category, Category.id == HabitTemplate.category_id)
        .outerjoin(Unit, Unit.id == HabitTemplate.unit_id)
        .filter(HabitTemplate.id == template_id, HabitTemplate.is_approved.is_(True))
        .first()
    )
    if row is None:
        return None
    measured = f" Measured in {row.unit_name}." if row.unit_name else ""
    description = truncate(
        f"Build the {row.name} habit with Upfler. Category: {row.category_name}.{measured} "
        "Track streaks, earn XP and stay consistent."
    )
    path = f"habits/{template_id}"
    body = (
        f"<h1>{escape(row.name)}</h1>"
        f"<p>Category: {escape(row.category_name)}</p>"
        + (f"<p>Measured in {escape(row.unit_name)}</p>" if row.unit_name else "")
        + "<p>Track this habit, build streaks and earn XP on Upfler.</p>"
    )
    return SeoPage(
        path=path,
        title=f"{row.name} habit · {SITE_NAME}",
        description=description,
        og_type="website",
        json_ld={
            "@context": "https://schema.org",
            "@type": "WebPage",
            "url": f"{SITE_URL}/{path}",
            "name": f"{row.name} habit",
            "description": description,
        },
        body=body,
    )


def _post_page(db: Session, post_id: UUID) -> SeoPage | None:
    post = (
        db.query(Post)
        .options(joinedload(Post.author).joinedload(User.user_avatar))
        .filter(Post.id == post_id, visible_post_clause(None))
        .first()
    )
    if post is None:
        return None
    author = post.author
    title_text = plain_text(post.title)
    content = plain_text(post.content)
    headline = truncate(title_text or content or "Post", 70)
    description = truncate(content or title_text or f"A post by {author.name} on Upfler.")
    path = f"p/{post_id}"
    body = (
        (f"<h1>{escape(title_text)}</h1>" if title_text else "")
        + f"<p>By {escape(author.name)} (@{escape(author.username)})</p>"
        + (f"<p>{escape(content)}</p>" if content else "")
    )
    return SeoPage(
        path=path,
        title=f"{headline} · {author.name} on {SITE_NAME}",
        description=description,
        og_type="article",
        image=image_url(_avatar(author)),
        json_ld={
            "@context": "https://schema.org",
            "@type": "SocialMediaPosting",
            "url": f"{SITE_URL}/{path}",
            "headline": headline,
            "articleBody": truncate(content, 5000),
            "datePublished": _iso(post.created_at),
            "dateModified": _iso(post.updated_at or post.created_at),
            "author": person(author),
        },
        body=body,
    )


def _learning_page(db: Session, learning_id: UUID) -> SeoPage | None:
    try:
        detail = get_learning_detail(db, learning_id, None)
    except HTTPException:
        return None
    author = detail.author
    author_url = f"{SITE_URL}/u/{quote(author.username)}"
    title_text = plain_text(detail.title)
    takeaway = plain_text(detail.takeaway)
    headline = truncate(title_text or "Learning", 70)
    description = truncate(takeaway or f"A learning shared by {author.name} on Upfler.")
    path = f"l/{learning_id}"
    body = (
        f"<h1>{escape(title_text)}</h1>"
        f"<p>By {escape(author.name)} (@{escape(author.username)})</p>"
        + (f"<p>{escape(takeaway)}</p>" if takeaway else "")
    )
    return SeoPage(
        path=path,
        title=f"{headline} · {author.name} on {SITE_NAME}",
        description=description,
        og_type="article",
        image=image_url(author.avatar_url),
        json_ld={
            "@context": "https://schema.org",
            "@type": "SocialMediaPosting",
            "url": f"{SITE_URL}/{path}",
            "headline": headline,
            "articleBody": truncate(takeaway or title_text, 5000),
            "datePublished": _iso(detail.created_at),
            "dateModified": _iso(detail.updated_at),
            "author": {
                "@type": "Person",
                "name": author.name,
                "alternateName": f"@{author.username}",
                "url": author_url,
            },
        },
        body=body,
    )


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def resolve_page(db: Session, path: str) -> SeoPage | None:
    for kind, pattern in ROUTES:
        match = pattern.fullmatch(path)
        if match is None:
            continue
        values = match.groupdict()
        if kind == "user":
            return _user_page(db, values["username"])
        if kind == "user_list":
            return _user_list_page(db, values["username"], values["list"])
        if kind == "user_habit":
            return _user_habit_page(db, values["username"], UUID(values["id"]))
        if kind == "template":
            return _template_page(db, UUID(values["id"]))
        if kind == "post":
            return _post_page(db, UUID(values["id"]))
        return _learning_page(db, UUID(values["id"]))
    return None


def _lastmod(value: date | datetime | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        value = value.date()
    return value.isoformat()


_sitemap_cache: dict[str, tuple[float, str]] = {}
_sitemap_lock = threading.Lock()


def cached_sitemap(name: str, build: Callable[[], str]) -> str:
    now = time.monotonic()
    with _sitemap_lock:
        cached = _sitemap_cache.get(name)
        if cached is not None and cached[0] > now:
            return cached[1]
    xml = build()
    with _sitemap_lock:
        _sitemap_cache[name] = (now + SITEMAP_TTL_SECONDS, xml)
    return xml


def clear_sitemap_cache() -> None:
    with _sitemap_lock:
        _sitemap_cache.clear()


def build_sitemap(entries: list[tuple[str, date | datetime | None]]) -> str:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<urlset xmlns="{SITEMAP_NAMESPACE}">',
    ]
    for loc, modified in entries[:SITEMAP_LIMIT]:
        lastmod = _lastmod(modified)
        suffix = f"<lastmod>{lastmod}</lastmod>" if lastmod else ""
        lines.append(f"<url><loc>{xml_escape(loc)}</loc>{suffix}</url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def users_sitemap(db: Session) -> str:
    rows = (
        db.query(User.username, User.updated_at)
        .filter(active_user_clause(), User.username.isnot(None))
        .order_by(User.updated_at.desc(), User.id)
        .limit(SITEMAP_LIMIT)
        .all()
    )
    return build_sitemap([(f"{SITE_URL}/u/{quote(row.username)}", row.updated_at) for row in rows])


def habits_sitemap(db: Session) -> str:
    templates = (
        db.query(HabitTemplate.id)
        .filter(HabitTemplate.is_approved.is_(True))
        .order_by(HabitTemplate.name, HabitTemplate.id)
        .limit(SITEMAP_LIMIT)
        .all()
    )
    entries: list[tuple[str, date | datetime | None]] = [
        (f"{SITE_URL}/habits/{row.id}", None) for row in templates
    ]
    remaining = SITEMAP_LIMIT - len(entries)
    if remaining > 0:
        modified = func.coalesce(UserHabit.last_logged_date, func.date(UserHabit.created_at))
        habits = (
            db.query(User.username, UserHabit.template_id, modified.label("modified"))
            .join(User, User.id == UserHabit.user_id)
            .filter(
                UserHabit.publishing_type == PublishingType.PUBLIC,
                active_user_clause(),
            )
            .order_by(modified.desc().nulls_last(), UserHabit.id)
            .limit(remaining)
            .all()
        )
        entries.extend(
            (f"{SITE_URL}/u/{quote(row.username)}/h/{row.template_id}", row.modified)
            for row in habits
        )
    return build_sitemap(entries)


def posts_sitemap(db: Session) -> str:
    posts = (
        db.query(Post.id, Post.updated_at, Post.created_at)
        .filter(visible_post_clause(None))
        .order_by(Post.created_at.desc(), Post.id)
        .limit(SITEMAP_LIMIT)
        .all()
    )
    entries: list[tuple[str, date | datetime | None]] = [
        (f"{SITE_URL}/p/{row.id}", row.updated_at or row.created_at) for row in posts
    ]
    remaining = SITEMAP_LIMIT - len(entries)
    if remaining > 0:
        learnings = (
            db.query(Learning.id, Learning.updated_at)
            .join(User, User.id == Learning.user_id)
            .filter(
                Learning.deleted_at.is_(None),
                Learning.publishing_type == PublishingType.PUBLIC,
                active_user_clause(),
            )
            .order_by(Learning.created_at.desc(), Learning.id)
            .limit(remaining)
            .all()
        )
        entries.extend((f"{SITE_URL}/l/{row.id}", row.updated_at) for row in learnings)
    return build_sitemap(entries)
