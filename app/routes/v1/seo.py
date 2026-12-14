from fastapi import APIRouter, Depends, Path
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session

from app.configs.config import settings
from app.core.rate_limit import SEO_RENDER_IP, limit_ip
from app.db.database import get_db
from app.services.seo import (
    cached_sitemap,
    habits_sitemap,
    posts_sitemap,
    resolve_page,
    users_sitemap,
)
from app.services.seo_html import load_shell, render_not_found, render_page

router = APIRouter(prefix="/seo", tags=["SEO"], include_in_schema=False)

SITEMAP_HEADERS = {"Cache-Control": "public, max-age=3600"}
PAGE_HEADERS = {"Cache-Control": "public, max-age=300"}


def _xml(content: str) -> Response:
    return Response(content, media_type="application/xml", headers=SITEMAP_HEADERS)


@router.get("/sitemap-users.xml")
def sitemap_users(db: Session = Depends(get_db)):
    return _xml(cached_sitemap("users", lambda: users_sitemap(db)))


@router.get("/sitemap-habits.xml")
def sitemap_habits(db: Session = Depends(get_db)):
    return _xml(cached_sitemap("habits", lambda: habits_sitemap(db)))


@router.get("/sitemap-posts.xml")
def sitemap_posts(db: Session = Depends(get_db)):
    return _xml(cached_sitemap("posts", lambda: posts_sitemap(db)))


@router.get(
    "/render/{path:path}", response_class=HTMLResponse, dependencies=[limit_ip(SEO_RENDER_IP)]
)
def render(path: str = Path(...), db: Session = Depends(get_db)):
    shell = load_shell(settings.WEB_INDEX_HTML)
    page = resolve_page(db, path)
    if page is None:
        return HTMLResponse(render_not_found(shell), status_code=404, headers=PAGE_HEADERS)
    return HTMLResponse(render_page(shell, page), headers=PAGE_HEADERS)
