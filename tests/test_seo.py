import json
import os
import re
import uuid
import xml.etree.ElementTree as ET

import pytest
from test_public_access import make_learning, seeded_owner, take_habit
from test_social_posts import make_post, register, set_status

SHELL = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Upfler - Build better habits</title>
    <meta name="description" content="Default description" />
    <meta name="robots" content="index, follow" />
    <link rel="canonical" href="https://upfler.com/" />
    <meta property="og:title" content="Upfler" />
    <meta property="og:description" content="Default og" />
    <meta property="og:url" content="https://upfler.com/" />
    <meta property="og:image" content="https://upfler.com/og.png" />
    <meta property="og:type" content="website" />
    <meta name="twitter:card" content="summary_large_image" />
    <meta name="twitter:title" content="Upfler" />
    <link rel="icon" href="/favicon.ico" />
    <script type="application/ld+json">{"@type":"WebSite"}</script>
    <script type="module" crossorigin src="/assets/index-abc.js"></script>
  </head>
  <body>
    <div id="root"></div>
  </body>
</html>
"""

NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
NASTY = "</script><script>alert(\"x\")</script> & 'q' <b>"


@pytest.fixture()
def shell(tmp_path, monkeypatch):
    from app.configs.config import settings

    path = tmp_path / "index.html"
    path.write_text(SHELL)
    monkeypatch.setattr(settings, "WEB_INDEX_HTML", path)
    return path


def render(client, path):
    response = client.get(f"/seo/render/{path}")
    assert response.headers["content-type"] == "text/html; charset=utf-8"
    assert response.headers["cache-control"] == "public, max-age=300"
    return response


def count(html, pattern):
    return len(re.findall(pattern, html, re.I))


def json_ld(html):
    blocks = re.findall(
        r'<script type="application/ld\+json" id="upfler-page-jsonld">(.*?)</script>', html, re.S
    )
    assert len(blocks) == 1
    return json.loads(blocks[0])


def meta(html, attr, key):
    match = re.search(rf'<meta {attr}="{re.escape(key)}" content="([^"]*)">', html)
    assert match, key
    return match.group(1)


def root(html):
    match = re.search(r'<div id="root"><main data-seo-fallback>(.*?)</main>', html, re.S)
    assert match
    return match.group(1)


def set_user(db, username, **values):
    from app.models.users import User

    db.query(User).filter(User.username == username).update(values)
    db.commit()


def approve(db, template_id):
    from app.models.habits.habit_templates import HabitTemplate

    db.query(HabitTemplate).filter(HabitTemplate.id == template_id).update({"is_approved": True})
    db.commit()


def assert_single_head(html):
    assert count(html, r"<title\b") == 1
    assert count(html, r'<meta name="description"') == 1
    assert count(html, r'rel="canonical"') == 1
    assert count(html, r'property="og:title"') == 1
    assert count(html, r'property="og:description"') == 1
    assert count(html, r'property="og:url"') == 1
    assert count(html, r'property="og:image"') == 1
    assert count(html, r'property="og:type"') == 1
    assert count(html, r'name="twitter:card"') == 1
    assert count(html, r'name="twitter:title"') == 1
    assert count(html, r'name="robots"') == 0
    assert count(html, r"application/ld\+json") == 1
    assert "Default description" not in html
    assert "summary_large_image" not in html
    assert '<script type="module" crossorigin src="/assets/index-abc.js"></script>' in html
    assert '<link rel="icon" href="/favicon.ico" />' in html
    assert '<meta charset="UTF-8" />' in html


def test_user_page_replaces_default_tags(client, db, shell, habit_fixtures):
    name, _, habits = seeded_owner(client, habit_fixtures)
    set_user(db, name, bio="I **love** [running](https://x.y) every `day`")

    response = render(client, f"u/{name}")
    assert response.status_code == 200
    html = response.text
    assert_single_head(html)
    assert f'<link rel="canonical" href="https://upfler.com/u/{name}">' in html
    assert meta(html, "name", "description") == "I love running every day"
    assert meta(html, "property", "og:url") == f"https://upfler.com/u/{name}"
    assert meta(html, "property", "og:type") == "profile"
    assert meta(html, "property", "og:image") == "https://upfler.com/icon-light-1024.png"
    assert meta(html, "name", "twitter:card") == "summary"
    assert f"(@{name}) · UpFler</title>" in html

    data = json_ld(html)
    assert data["@type"] == "ProfilePage"
    assert data["mainEntity"]["@type"] == "Person"
    assert data["mainEntity"]["alternateName"] == f"@{name}"

    summary = root(html)
    assert f"@{name}" in summary
    assert "I love running every day" in summary

    from app.models.habits.habit_templates import HabitTemplate

    names = {
        kind: db.get(HabitTemplate, uuid.UUID(template_id)).name
        for kind, template_id in habits.items()
    }
    assert names["PUBLIC"] in summary
    assert names["FRIENDS"] not in html
    assert names["PRIVATE"] not in html


def test_follow_lists_render_profile_noindex_follow(client, shell):
    name, _ = register(client)
    for kind in ("followers", "following"):
        response = render(client, f"u/{name}/{kind}")
        assert response.status_code == 200
        html = response.text
        assert count(html, r'name="robots"') == 1
        assert '<meta name="robots" content="noindex,follow">' in html
        assert f'<link rel="canonical" href="https://upfler.com/u/{name}/{kind}">' in html
        assert json_ld(html)["@type"] == "ProfilePage"
        assert f"@{name}" in root(html)
    assert_not_found(render(client, f"u/nobody{uuid.uuid4().hex[:6]}/followers"))


def test_https_avatar_used_as_image(client, db, shell):
    from app.models.avatars import UserAvatar
    from app.models.users import User

    name, _ = register(client)
    user = db.query(User).filter(User.username == name).one()
    avatar = db.get(UserAvatar, user.id)
    if avatar is None:
        avatar = UserAvatar(user_id=user.id, svg_data="")
        db.add(avatar)
    avatar.svg_data = "https://cdn.upfler.com/a.png"
    db.commit()

    html = render(client, f"u/{name}").text
    assert meta(html, "property", "og:image") == "https://cdn.upfler.com/a.png"


def test_escaping_user_fields(client, db, shell):
    name, _ = register(client)
    set_user(db, name, first_name=NASTY, bio=NASTY)

    html = render(client, f"u/{name}").text
    assert "<script>alert" not in html
    assert "<b>" not in html
    assert count(html, r"</script>") == 2
    assert "&lt;/script&gt;" in html
    assert "&quot;x&quot;" in html and "&#x27;q&#x27;" in html
    data = json_ld(html)
    assert data["mainEntity"]["name"].startswith(NASTY)
    assert data["mainEntity"]["description"] == NASTY
    assert meta(html, "name", "description").startswith("&lt;/script&gt;")


def test_post_page_and_escaping(client, db, shell):
    name, owner = register(client)
    post_id = make_post(client, owner, "PUBLIC", content=f"Hello {NASTY}", title="My <title>")

    html = render(client, f"p/{post_id}").text
    assert_single_head(html)
    assert "<script>alert" not in html
    assert "<title>My &lt;title&gt;" in html
    assert f'<link rel="canonical" href="https://upfler.com/p/{post_id}">' in html
    assert meta(html, "property", "og:type") == "article"
    data = json_ld(html)
    assert data["@type"] == "SocialMediaPosting"
    assert data["articleBody"] == f"Hello {NASTY}"
    assert data["author"]["url"] == f"https://upfler.com/u/{name}"
    assert "Hello &lt;/script&gt;" in root(html)


def test_description_is_truncated(client, db, shell):
    _, owner = register(client)
    post_id = make_post(client, owner, "PUBLIC", content="word " * 200)
    description = meta(render(client, f"p/{post_id}").text, "name", "description")
    assert len(description) <= 160
    assert description.endswith("…")


def test_learning_page(client, shell):
    _, owner = register(client)
    learning_id = make_learning(client, owner, "PUBLIC")
    html = render(client, f"l/{learning_id}").text
    assert_single_head(html)
    assert f'<link rel="canonical" href="https://upfler.com/l/{learning_id}">' in html
    assert json_ld(html)["@type"] == "SocialMediaPosting"


def test_habit_pages(client, db, shell, habit_fixtures):
    name, _, habits = seeded_owner(client, habit_fixtures)
    approve(db, habits["PUBLIC"])

    user_habit = render(client, f"u/{name}/h/{habits['PUBLIC']}")
    assert user_habit.status_code == 200
    assert_single_head(user_habit.text)
    assert json_ld(user_habit.text)["@type"] == "WebPage"
    assert "Goal: 5 Kilometers a day" in root(user_habit.text)

    template = render(client, f"habits/{habits['PUBLIC']}")
    assert template.status_code == 200
    assert_single_head(template.text)
    assert json_ld(template.text)["@type"] == "WebPage"
    assert f'href="https://upfler.com/habits/{habits["PUBLIC"]}"' in template.text


def assert_not_found(response):
    assert response.status_code == 404
    html = response.text
    assert count(html, r'<meta name="robots" content="noindex">') == 1
    assert count(html, r'name="robots"') == 1
    assert count(html, r"<title>Page not found · UpFler</title>") == 1
    assert count(html, r"<title") == 1
    for managed in ('rel="canonical"', 'name="description"', 'property="og:', 'name="twitter:', "ld+json"):
        assert managed not in html
    assert '<link rel="icon" href="/favicon.ico" />' in html
    assert '<script type="module" crossorigin src="/assets/index-abc.js"></script>' in html
    assert '<div id="root"></div>' in html


def test_not_found_and_private_content(client, db, shell, habit_fixtures):
    name, owner, habits = seeded_owner(client, habit_fixtures)
    friends_post = make_post(client, owner, "FRIENDS")
    private_post = make_post(client, owner, "PRIVATE")
    friends_learning = make_learning(client, owner, "FRIENDS")
    private_learning = make_learning(client, owner, "PRIVATE")
    deleted_post = make_post(client, owner, "PUBLIC")
    assert client.delete(f"/social/posts/{deleted_post}", headers=owner).status_code == 204

    paths = [
        f"u/nobody{uuid.uuid4().hex[:6]}",
        f"u/{name}/h/{habits['FRIENDS']}",
        f"u/{name}/h/{habits['PRIVATE']}",
        f"u/{name}/h/{uuid.uuid4()}",
        f"habits/{habits['FRIENDS']}",
        f"habits/{uuid.uuid4()}",
        f"p/{friends_post}",
        f"p/{private_post}",
        f"p/{deleted_post}",
        f"l/{friends_learning}",
        f"l/{private_learning}",
        "p/not-a-uuid",
        f"u/{name}/extra",
        f"u/{name}/",
        "x/y",
        "",
    ]
    for path in paths:
        assert_not_found(render(client, path))


def test_inactive_accounts_not_rendered(client, db, shell, habit_fixtures):
    name, owner, habits = seeded_owner(client, habit_fixtures)
    post_id = make_post(client, owner, "PUBLIC")
    learning_id = make_learning(client, owner, "PUBLIC")
    set_status(db, name, "SUSPENDED")
    for path in (f"u/{name}", f"u/{name}/h/{habits['PUBLIC']}", f"p/{post_id}", f"l/{learning_id}"):
        assert_not_found(render(client, path))


def test_shell_cache_follows_mtime(client, shell):
    name, _ = register(client)
    assert "index-abc.js" in render(client, f"u/{name}").text
    shell.write_text(SHELL.replace("index-abc.js", "index-def.js"))
    stat = shell.stat()
    os.utime(shell, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
    html = render(client, f"u/{name}").text
    assert "index-def.js" in html
    assert "index-abc.js" not in html


def test_missing_shell_still_renders(client, tmp_path, monkeypatch):
    from app.configs.config import settings

    monkeypatch.setattr(settings, "WEB_INDEX_HTML", tmp_path / "missing.html")
    name, _ = register(client)
    html = render(client, f"u/{name}").text
    assert f'<link rel="canonical" href="https://upfler.com/u/{name}">' in html
    assert f"@{name}" in root(html)


def test_plain_text_strips_markdown():
    from app.services.seo import plain_text

    assert plain_text(
        "# Title\n\n> **bold** and _em_ my_var_name\n- [link](https://a.b) `code`"
    ) == ("Title bold and em my_var_name link code")


def sitemap(client, name):
    response = client.get(f"/seo/sitemap-{name}.xml")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/xml")
    tree = ET.fromstring(response.content)
    assert tree.tag == "{http://www.sitemaps.org/schemas/sitemap/0.9}urlset"
    urls = {}
    for node in tree.findall("s:url", NS):
        lastmod = node.find("s:lastmod", NS)
        if lastmod is not None:
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", lastmod.text)
        urls[node.find("s:loc", NS).text] = lastmod.text if lastmod is not None else None
    return urls


def test_users_sitemap(client, db):
    active, _ = register(client)
    suspended, _ = register(client)
    deleted, _ = register(client)
    set_status(db, suspended, "SUSPENDED")
    set_status(db, deleted, "DELETED")

    urls = sitemap(client, "users")
    assert urls[f"https://upfler.com/u/{active}"] is not None
    assert f"https://upfler.com/u/{suspended}" not in urls
    assert f"https://upfler.com/u/{deleted}" not in urls


def test_habits_sitemap(client, db, habit_fixtures):
    name, _, habits = seeded_owner(client, habit_fixtures)
    gone, gone_headers = register(client)
    gone_habit = take_habit(client, gone_headers, habit_fixtures, "Gone", "PUBLIC")
    set_status(db, gone, "DELETED")
    approve(db, habits["PUBLIC"])

    urls = sitemap(client, "habits")
    assert urls[f"https://upfler.com/u/{name}/h/{habits['PUBLIC']}"] is not None
    assert f"https://upfler.com/u/{name}/h/{habits['FRIENDS']}" not in urls
    assert f"https://upfler.com/u/{name}/h/{habits['PRIVATE']}" not in urls
    assert f"https://upfler.com/u/{gone}/h/{gone_habit}" not in urls
    assert f"https://upfler.com/habits/{habits['PUBLIC']}" in urls
    assert f"https://upfler.com/habits/{habits['FRIENDS']}" not in urls


def test_posts_sitemap(client, db):
    name, owner = register(client)
    gone, gone_headers = register(client)
    public_post = make_post(client, owner, "PUBLIC")
    friends_post = make_post(client, owner, "FRIENDS")
    private_post = make_post(client, owner, "PRIVATE")
    deleted_post = make_post(client, owner, "PUBLIC")
    client.delete(f"/social/posts/{deleted_post}", headers=owner)
    gone_post = make_post(client, gone_headers, "PUBLIC")
    public_learning = make_learning(client, owner, "PUBLIC")
    friends_learning = make_learning(client, owner, "FRIENDS")
    gone_learning = make_learning(client, gone_headers, "PUBLIC")
    set_status(db, gone, "SUSPENDED")

    urls = sitemap(client, "posts")
    assert urls[f"https://upfler.com/p/{public_post}"] is not None
    assert urls[f"https://upfler.com/l/{public_learning}"] is not None
    for hidden in (friends_post, private_post, deleted_post, gone_post):
        assert f"https://upfler.com/p/{hidden}" not in urls
    for hidden in (friends_learning, gone_learning):
        assert f"https://upfler.com/l/{hidden}" not in urls


def test_sitemap_limit(monkeypatch):
    from app.services import seo

    monkeypatch.setattr(seo, "SITEMAP_LIMIT", 2)
    xml = seo.build_sitemap([(f"https://upfler.com/u/a{i}", None) for i in range(5)])
    assert xml.count("<url>") == 2


def test_seo_routes_public_and_hidden_from_docs(app):
    from app.configs.config import Settings
    from main import create_app

    assert not any(path.startswith("/seo") for path in app.openapi()["paths"])
    production = Settings(
        ENVIRONMENT="production",
        SECRET_KEY="x" * 40,
        SESSION_SECRET_KEY="y" * 40,
        TRUSTED_HOSTS=["api.upfler.com"],
        DEBUG=False,
    )
    assert create_app(production).openapi_url is None


def test_sitemap_is_cached_for_an_hour(client, monkeypatch):
    from app.services import seo

    now = [1000.0]
    monkeypatch.setattr(seo.time, "monotonic", lambda: now[0])
    first = sitemap(client, "users")
    newcomer, _ = register(client)
    assert sitemap(client, "users") == first
    now[0] += seo.SITEMAP_TTL_SECONDS - 1
    assert f"https://upfler.com/u/{newcomer}" not in sitemap(client, "users")
    now[0] += 2
    assert f"https://upfler.com/u/{newcomer}" in sitemap(client, "users")


def test_render_is_rate_limited_per_ip(app, monkeypatch, shell):
    from fastapi.testclient import TestClient

    from app.core import rate_limit

    rate_limit.limiter.reset()
    monkeypatch.setattr(rate_limit.limiter, "enabled", True)
    monkeypatch.setattr(rate_limit.SEO_RENDER_IP, "limit", 3)
    crawler = TestClient(app, client=("198.51.100.7", 1), raise_server_exceptions=False)
    other = TestClient(app, client=("198.51.100.8", 1), raise_server_exceptions=False)
    codes = [crawler.get("/seo/render/u/nobody_here").status_code for _ in range(4)]
    assert codes == [404, 404, 404, 429]
    assert other.get("/seo/render/u/nobody_here").status_code == 404
    rate_limit.limiter.reset()


def test_plain_text_input_is_capped():
    import time as clock

    from app.services.seo import PLAIN_TEXT_INPUT_LIMIT, plain_text

    assert len(plain_text("a" * 10_000)) == PLAIN_TEXT_INPUT_LIMIT
    started = clock.perf_counter()
    plain_text("*a " * 200_000)
    plain_text("_" * 200_000)
    assert clock.perf_counter() - started < 1
