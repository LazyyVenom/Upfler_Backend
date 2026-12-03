from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.core.rate_limit import SOCIAL_TOGGLE, limit_user
from app.db.database import get_db
from app.models.bookmarks import BookmarkTarget
from app.models.users import User
from app.schemas.bookmarks import BookmarkItem
from app.services import bookmarks as bookmarks_service

router = APIRouter(prefix="/bookmarks", tags=["Bookmarks"])


@router.get("", response_model=Page[BookmarkItem])
def list_bookmarks(
    target_type: BookmarkTarget | None = Query(None, alias="type"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return paginate(
        bookmarks_service.build_bookmarks_query(db, user, target_type),
        transformer=bookmarks_service.to_bookmark_items,
    )


@router.put(
    "/{target_type}/{target_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[limit_user(SOCIAL_TOGGLE)],
)
def add_bookmark(
    target_type: BookmarkTarget,
    target_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    bookmarks_service.add_bookmark(db, user, target_type, target_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/{target_type}/{target_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[limit_user(SOCIAL_TOGGLE)],
)
def remove_bookmark(
    target_type: BookmarkTarget,
    target_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    bookmarks_service.remove_bookmark(db, user, target_type, target_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
