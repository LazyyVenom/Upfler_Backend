from uuid import UUID

from sqlalchemy import and_, exists, or_
from sqlalchemy.orm import aliased

from app.models.follows import Follow
from app.models.posts import Post
from app.models.users import AccountStatus, User
from app.schemas.common_enums import PublishingType


def active_author_clause():
    author = aliased(User)
    return exists().where(
        author.id == Post.user_id,
        author.deleted_at.is_(None),
        author.account_status == AccountStatus.ACTIVE,
    )


def mutual_follow_clause(viewer_id: UUID):
    forward = aliased(Follow)
    backward = aliased(Follow)
    return and_(
        exists().where(forward.follower_id == viewer_id, forward.following_id == Post.user_id),
        exists().where(backward.follower_id == Post.user_id, backward.following_id == viewer_id),
    )


def visible_post_clause(viewer_id: UUID | None):
    base = and_(Post.deleted_at.is_(None), active_author_clause())
    if viewer_id is None:
        return and_(base, Post.publishing_type == PublishingType.PUBLIC)
    return and_(
        base,
        or_(
            Post.user_id == viewer_id,
            Post.publishing_type == PublishingType.PUBLIC,
            and_(
                Post.publishing_type == PublishingType.FRIENDS,
                mutual_follow_clause(viewer_id),
            ),
        ),
    )
