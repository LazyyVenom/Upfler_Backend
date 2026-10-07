from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import and_, exists, or_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, aliased

from app.models.avatars import UserAvatar
from app.models.bookmarks import Bookmark, BookmarkTarget
from app.models.categories import Category
from app.models.follows import Follow
from app.models.habits.habit_templates import HabitTemplate
from app.models.posts import Post
from app.models.users import AccountStatus, User
from app.schemas.bookmarks import BookmarkAuthor, BookmarkItem
from app.schemas.common_enums import PublishingType
from app.services.habits import get_template_or_404


def _visible_post_clause(viewer_id: UUID):
    forward = aliased(Follow)
    backward = aliased(Follow)
    friends = and_(
        exists().where(
            forward.follower_id == viewer_id, forward.following_id == Post.user_id
        ),
        exists().where(
            backward.follower_id == Post.user_id, backward.following_id == viewer_id
        ),
    )
    author = aliased(User)
    active_author = exists().where(
        author.id == Post.user_id,
        author.deleted_at.is_(None),
        author.account_status == AccountStatus.ACTIVE,
    )
    return and_(
        Post.deleted_at.is_(None),
        active_author,
        or_(
            Post.user_id == viewer_id,
            Post.publishing_type == PublishingType.PUBLIC,
            and_(Post.publishing_type == PublishingType.FRIENDS, friends),
        ),
    )


def add_bookmark(
    db: Session, user: User, target_type: BookmarkTarget, target_id: UUID
) -> None:
    if target_type == BookmarkTarget.POST:
        visible = (
            db.query(Post.id)
            .filter(Post.id == target_id, _visible_post_clause(user.id))
            .first()
        )
        if not visible:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Post not found")
    else:
        get_template_or_404(db, target_id, user.id)

    db.execute(
        insert(Bookmark)
        .values(user_id=user.id, target_type=target_type.value, target_id=target_id)
        .on_conflict_do_nothing(constraint="bookmark_target_uc")
    )
    db.commit()


def remove_bookmark(
    db: Session, user: User, target_type: BookmarkTarget, target_id: UUID
) -> None:
    db.query(Bookmark).filter(
        Bookmark.user_id == user.id,
        Bookmark.target_type == target_type.value,
        Bookmark.target_id == target_id,
    ).delete(synchronize_session=False)
    db.commit()


def get_bookmarked_post_ids(
    db: Session, user_id: UUID | None, post_ids: list[UUID]
) -> set[UUID]:
    if not user_id or not post_ids:
        return set()
    rows = (
        db.query(Bookmark.target_id)
        .filter(
            Bookmark.user_id == user_id,
            Bookmark.target_type == BookmarkTarget.POST.value,
            Bookmark.target_id.in_(post_ids),
        )
        .all()
    )
    return {row.target_id for row in rows}


def build_bookmarks_query(
    db: Session, user: User, target_type: BookmarkTarget | None = None
):
    query = (
        db.query(
            Bookmark.id,
            Bookmark.target_type,
            Bookmark.target_id,
            Bookmark.created_at,
            Post.title.label("post_title"),
            Post.content.label("post_content"),
            User.username.label("author_username"),
            User.first_name.label("author_first_name"),
            User.last_name.label("author_last_name"),
            UserAvatar.svg_data.label("author_avatar"),
            HabitTemplate.name.label("template_name"),
            Category.name.label("category_name"),
        )
        .select_from(Bookmark)
        .outerjoin(
            Post,
            and_(
                Bookmark.target_type == BookmarkTarget.POST.value,
                Post.id == Bookmark.target_id,
            ),
        )
        .outerjoin(User, User.id == Post.user_id)
        .outerjoin(UserAvatar, UserAvatar.user_id == User.id)
        .outerjoin(
            HabitTemplate,
            and_(
                Bookmark.target_type == BookmarkTarget.HABIT_TEMPLATE.value,
                HabitTemplate.id == Bookmark.target_id,
            ),
        )
        .outerjoin(Category, Category.id == HabitTemplate.category_id)
        .filter(
            Bookmark.user_id == user.id,
            or_(
                and_(
                    Bookmark.target_type == BookmarkTarget.POST.value,
                    Post.id.is_not(None),
                    _visible_post_clause(user.id),
                ),
                and_(
                    Bookmark.target_type == BookmarkTarget.HABIT_TEMPLATE.value,
                    HabitTemplate.id.is_not(None),
                ),
            ),
        )
    )
    if target_type:
        query = query.filter(Bookmark.target_type == target_type.value)
    return query.order_by(Bookmark.created_at.desc(), Bookmark.id)


def to_bookmark_items(rows) -> list[BookmarkItem]:
    items = []
    for row in rows:
        target = BookmarkTarget(row.target_type)
        if target == BookmarkTarget.POST:
            full_name = " ".join(
                part for part in (row.author_first_name, row.author_last_name) if part
            )
            items.append(
                BookmarkItem(
                    id=row.id,
                    target_type=target,
                    target_id=row.target_id,
                    created_at=row.created_at,
                    title=row.post_title,
                    content=row.post_content,
                    author=BookmarkAuthor(
                        username=row.author_username,
                        name=full_name,
                        avatar_url=row.author_avatar or None,
                    )
                    if row.author_username
                    else None,
                )
            )
        else:
            items.append(
                BookmarkItem(
                    id=row.id,
                    target_type=target,
                    target_id=row.target_id,
                    created_at=row.created_at,
                    title=row.template_name,
                    category_name=row.category_name,
                )
            )
    return items
