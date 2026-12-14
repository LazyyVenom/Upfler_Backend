from uuid import UUID

from sqlalchemy import and_, exists, func, or_
from sqlalchemy.orm import Session, aliased

from app.models.comments import PostComment
from app.models.moderation import Block
from app.models.posts import Post
from app.models.users import User
from app.services.blocks import not_blocked_clause
from app.services.post_visibility import reportable_post_clause, visible_post_clause
from app.services.visibility import active_user_clause


def _unblocked_thread_clause():
    commenter = aliased(User)
    post = aliased(Post)
    return and_(
        PostComment.hidden_at.is_(None),
        exists().where(commenter.id == PostComment.user_id, active_user_clause(commenter)),
        ~exists().where(
            post.id == PostComment.post_id,
            or_(
                and_(Block.blocker_id == post.user_id, Block.blocked_id == PostComment.user_id),
                and_(Block.blocker_id == PostComment.user_id, Block.blocked_id == post.user_id),
            ),
        ),
    )


def listed_comment_clause(viewer_id: UUID | None):
    return and_(_unblocked_thread_clause(), not_blocked_clause(viewer_id, PostComment.user_id))


def reportable_comment_clause(reporter_id: UUID):
    return and_(
        _unblocked_thread_clause(),
        exists().where(Post.id == PostComment.post_id, reportable_post_clause(reporter_id)),
    )


def visible_comment_clause(viewer_id: UUID | None):
    return and_(
        listed_comment_clause(viewer_id),
        exists().where(Post.id == PostComment.post_id, visible_post_clause(viewer_id)),
    )


def comment_counts(db: Session, post_ids: list[UUID], viewer_id: UUID | None) -> dict[UUID, int]:
    if not post_ids:
        return {}
    rows = (
        db.query(PostComment.post_id, func.count())
        .filter(PostComment.post_id.in_(post_ids), listed_comment_clause(viewer_id))
        .group_by(PostComment.post_id)
        .all()
    )
    return dict(rows)
