from collections.abc import Iterable
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.models.comments import PostComment
from app.models.posts import Post
from app.models.users import User
from app.schemas.social.comments import CommentCreate, CommentListResponse, CommentResponse
from app.services.comment_visibility import listed_comment_clause
from app.services.mentions import shown_mentions, visible_handles
from app.services.post_visibility import visible_post_clause
from app.services.posts import _LevelLookup, author_info


def _visible_post_or_404(db: Session, post_id: UUID, viewer_id: UUID | None) -> Post:
    post = db.query(Post).filter(Post.id == post_id, visible_post_clause(viewer_id)).first()
    if post is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Post not found")
    return post


def _build_responses(
    db: Session, post: Post, comments: Iterable[PostComment], viewer_id: UUID | None
) -> list[CommentResponse]:
    comments = list(comments)
    level_of = _LevelLookup(db)
    handles = visible_handles(db, (comment.mentions for comment in comments), viewer_id)
    return [
        CommentResponse(
            id=comment.id,
            post_id=comment.post_id,
            content=comment.content,
            mentions=shown_mentions(comment.mentions, handles),
            created_at=comment.created_at,
            author=author_info(comment.author, level_of),
            can_delete=viewer_id is not None and viewer_id in (comment.user_id, post.user_id),
        )
        for comment in comments
    ]


def list_comments(
    db: Session, post_id: UUID, current_user: User | None, page: int, size: int
) -> CommentListResponse:
    viewer_id = current_user.id if current_user else None
    post = _visible_post_or_404(db, post_id, viewer_id)
    query = db.query(PostComment).filter(
        PostComment.post_id == post.id, listed_comment_clause(viewer_id)
    )
    total = query.count()
    comments = (
        query.options(joinedload(PostComment.author).joinedload(User.user_avatar))
        .order_by(PostComment.created_at.asc(), PostComment.id)
        .offset((page - 1) * size)
        .limit(size)
        .all()
    )
    return CommentListResponse(items=_build_responses(db, post, comments, viewer_id), total=total)


def create_comment(
    db: Session, post_id: UUID, current_user: User, data: CommentCreate
) -> CommentResponse:
    post = _visible_post_or_404(db, post_id, current_user.id)
    comment = PostComment(post_id=post.id, user_id=current_user.id, content=data.content)
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return _build_responses(db, post, [comment], current_user.id)[0]


def delete_comment(db: Session, comment_id: UUID, current_user: User) -> None:
    comment = (
        db.query(PostComment)
        .join(Post, Post.id == PostComment.post_id)
        .filter(
            PostComment.id == comment_id,
            or_(PostComment.user_id == current_user.id, Post.user_id == current_user.id),
        )
        .with_for_update(of=PostComment)
        .first()
    )
    if comment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Comment not found")
    db.delete(comment)
    db.commit()
