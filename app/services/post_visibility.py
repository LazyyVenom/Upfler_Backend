from uuid import UUID

from sqlalchemy import and_, exists, or_
from sqlalchemy.orm import aliased

from app.models.enums import PublishingType
from app.models.follows import Follow
from app.models.posts import Post
from app.models.users import User
from app.services.blocks import blocked_pair_clause, not_blocked_clause
from app.services.visibility import active_user_clause


def active_author_clause():
    author = aliased(User)
    return exists().where(author.id == Post.user_id, active_user_clause(author))


def mutual_follow_clause(viewer_id: UUID):
    forward = aliased(Follow)
    backward = aliased(Follow)
    return and_(
        exists().where(forward.follower_id == viewer_id, forward.following_id == Post.user_id),
        exists().where(backward.follower_id == Post.user_id, backward.following_id == viewer_id),
    )


def visible_post_clause(viewer_id: UUID | None):
    base = and_(Post.deleted_at.is_(None), Post.hidden_at.is_(None), active_author_clause())
    if viewer_id is None:
        return and_(base, Post.publishing_type == PublishingType.PUBLIC)
    return and_(
        base,
        not_blocked_clause(viewer_id, Post.user_id),
        or_(
            Post.user_id == viewer_id,
            Post.publishing_type == PublishingType.PUBLIC,
            and_(
                Post.publishing_type == PublishingType.FRIENDS,
                mutual_follow_clause(viewer_id),
            ),
        ),
    )


def reportable_post_clause(reporter_id: UUID):
    return and_(
        Post.deleted_at.is_(None),
        Post.hidden_at.is_(None),
        active_author_clause(),
        or_(
            Post.user_id == reporter_id,
            Post.publishing_type == PublishingType.PUBLIC,
            and_(
                Post.publishing_type == PublishingType.FRIENDS,
                or_(
                    mutual_follow_clause(reporter_id),
                    blocked_pair_clause(reporter_id, Post.user_id),
                ),
            ),
        ),
    )
