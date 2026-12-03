from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, get_optional_current_user
from app.core.rate_limit import POSTS, SOCIAL_TOGGLE, limit_user
from app.db.database import get_db
from app.models.users import User
from app.schemas.social.posts import (
    FeedListResponse,
    PostCreate,
    PostResponse,
    ReactionToggleRequest,
    ReactionToggleResponse,
)
from app.services import posts as posts_service

router = APIRouter(prefix="/social", tags=["Social Posts & Feed"])


@router.get("/feed", response_model=FeedListResponse)
def get_feed(
    filter_type: posts_service.FeedFilter = Query("all", alias="filter"),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_current_user),
):
    return posts_service.get_feed(
        db, current_user=user, filter_type=filter_type, page=page, size=size
    )


@router.get("/users/{username}/posts", response_model=FeedListResponse)
def get_user_posts(
    username: str = Path(...),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    exclude_post_id: UUID | None = Query(None),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_current_user),
):
    return posts_service.get_user_posts(
        db,
        username=username,
        current_user=user,
        page=page,
        size=size,
        exclude_post_id=exclude_post_id,
    )


@router.post(
    "/posts",
    response_model=PostResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[limit_user(POSTS)],
)
def create_post(
    request: PostCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return posts_service.create_post(db, current_user=user, data=request)


@router.get("/posts/{post_id}", response_model=PostResponse)
def get_post(
    post_id: UUID = Path(...),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_current_user),
):
    return posts_service.get_post_by_id(db, post_id=post_id, current_user=user)


@router.delete("/posts/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_post(
    post_id: UUID = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    posts_service.delete_post(db, post_id=post_id, current_user=user)


@router.post(
    "/posts/{post_id}/react",
    response_model=ReactionToggleResponse,
    dependencies=[limit_user(SOCIAL_TOGGLE)],
)
def toggle_reaction(
    request: ReactionToggleRequest,
    post_id: UUID = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return posts_service.toggle_reaction(
        db, post_id=post_id, current_user=user, reaction_type=request.reaction_type
    )
