from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, get_optional_current_user
from app.core.rate_limit import COMMENTS, limit_user
from app.db.database import get_db
from app.models.users import User
from app.schemas.social.comments import CommentCreate, CommentListResponse, CommentResponse
from app.services import comments as comments_service

router = APIRouter(prefix="/social", tags=["Social Comments"])


@router.get("/posts/{post_id}/comments", response_model=CommentListResponse)
def list_comments(
    post_id: UUID = Path(...),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_current_user),
):
    return comments_service.list_comments(db, post_id, user, page, size)


@router.post(
    "/posts/{post_id}/comments",
    response_model=CommentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[limit_user(COMMENTS)],
)
def create_comment(
    request: CommentCreate,
    post_id: UUID = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return comments_service.create_comment(db, post_id, user, request)


@router.delete("/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_comment(
    comment_id: UUID = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    comments_service.delete_comment(db, comment_id, user)
