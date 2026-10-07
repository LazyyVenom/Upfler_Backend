from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session, joinedload

from app.models.follows import Follow
from app.models.habits.habit_loggings import HabitLogging
from app.models.learnings import Learning
from app.models.notifications import Notification, NotificationType
from app.models.posts import AttachmentType, Post, PostAttachment, PostReaction, ReactionType
from app.models.user_interests import UserInterest
from app.models.users import AccountStatus, User
from app.schemas.common_enums import PublishingType
from app.schemas.social.posts import (
    AuthorInfo,
    FeedListResponse,
    PostAttachmentResponse,
    PostCreate,
    PostResponse,
    ReactionsSummary,
    ReactionToggleResponse,
    UserReactions,
)
from app.services.bookmarks import get_bookmarked_post_ids
from app.services.notifications import notify, retract
from app.services.xp import get_xp_status


def _build_post_response(
    db: Session,
    post: Post,
    current_user_id: UUID | None = None,
    bookmarked_ids: set[UUID] | None = None,
) -> PostResponse:
    # 1. Author Info
    author = post.author
    avatar_url = author.user_avatar.svg_data if (author and author.user_avatar and author.user_avatar.svg_data) else None

    author_name = author.name if author else "Anonymous"
    author_username = author.username if author else "user"
    xp_points = author.xp_points if author else 0
    xp_info = get_xp_status(db, xp_points)

    author_info = AuthorInfo(
        username=author_username,
        name=author_name,
        avatar_url=avatar_url,
        level=xp_info["level"],
        tier_name=xp_info["tier"],
    )

    # 2. Attachments
    attachment_responses: list[PostAttachmentResponse] = []
    for att in post.attachments:
        attachment_responses.append(
            PostAttachmentResponse(
                id=att.id,
                attachment_type=att.attachment_type,
                habit_log_id=att.habit_log_id,
                learning_id=att.learning_id,
                goal_id=att.goal_id,
                task_id=att.task_id,
                snapshot_data=att.snapshot_data,
                created_at=att.created_at,
            )
        )

    # 3. Reactions Summary
    reactions_counts = {ReactionType.FIRE: 0, ReactionType.CLAP: 0, ReactionType.ROCKET: 0, ReactionType.INSPIRED: 0}
    user_reacts = {ReactionType.FIRE: False, ReactionType.CLAP: False, ReactionType.ROCKET: False, ReactionType.INSPIRED: False}

    reactions = (
        db.query(PostReaction)
        .join(User, User.id == PostReaction.user_id)
        .filter(PostReaction.post_id == post.id, User.account_status == AccountStatus.ACTIVE)
        .all()
    )
    for r in reactions:
        reactions_counts[r.reaction_type] = reactions_counts.get(r.reaction_type, 0) + 1
        if current_user_id and r.user_id == current_user_id:
            user_reacts[r.reaction_type] = True

    reactions_summary = ReactionsSummary(
        fire=reactions_counts[ReactionType.FIRE],
        clap=reactions_counts[ReactionType.CLAP],
        rocket=reactions_counts[ReactionType.ROCKET],
        inspired=reactions_counts[ReactionType.INSPIRED],
    )

    user_reactions = UserReactions(
        fire=user_reacts[ReactionType.FIRE],
        clap=user_reacts[ReactionType.CLAP],
        rocket=user_reacts[ReactionType.ROCKET],
        inspired=user_reacts[ReactionType.INSPIRED],
    )

    return PostResponse(
        id=post.id,
        user_id=post.user_id,
        title=post.title,
        content=post.content,
        publishing_type=post.publishing_type,
        created_at=post.created_at,
        updated_at=post.updated_at,
        attachments=attachment_responses,
        author=author_info,
        reactions=reactions_summary,
        user_reactions=user_reactions,
        is_bookmarked=post.id in (bookmarked_ids or set()),
    )


def create_post(db: Session, current_user: User, data: PostCreate) -> PostResponse:
    post = Post(
        user_id=current_user.id,
        title=data.title,
        content=data.content,
        publishing_type=data.publishing_type,
    )
    db.add(post)
    db.flush()  # to get post.id

    for att_data in data.attachments:
        if att_data.attachment_type == AttachmentType.HABIT_LOG:
            owned = (
                att_data.habit_log_id is not None
                and db.query(HabitLogging.id)
                .filter(
                    HabitLogging.id == att_data.habit_log_id,
                    HabitLogging.user_id == current_user.id,
                )
                .first()
                is not None
            )
            if not owned:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, "Invalid habit_log_id"
                )

        learning_id = att_data.learning_id
        # If user created a new learning on the fly
        if att_data.attachment_type == AttachmentType.LEARNING and att_data.new_learning:
            new_learning = Learning(
                user_id=current_user.id,
                title=att_data.new_learning.title,
                takeaway=att_data.new_learning.takeaway,
                category=att_data.new_learning.category,
            )
            db.add(new_learning)
            db.flush()
            learning_id = new_learning.id
            if not att_data.snapshot_data:
                att_data.snapshot_data = {
                    "title": new_learning.title,
                    "takeaway": new_learning.takeaway,
                    "category": new_learning.category,
                }

        attachment = PostAttachment(
            post_id=post.id,
            attachment_type=att_data.attachment_type,
            habit_log_id=att_data.habit_log_id,
            learning_id=learning_id,
            goal_id=att_data.goal_id,
            task_id=att_data.task_id,
            snapshot_data=att_data.snapshot_data,
        )
        db.add(attachment)

    db.commit()
    db.refresh(post)
    return _build_post_response(db, post, current_user.id)


def get_feed(
    db: Session,
    current_user: User | None = None,
    filter_type: str = "all",
    page: int = 1,
    size: int = 20,
) -> FeedListResponse:
    query = db.query(Post).filter(Post.deleted_at.is_(None))

    if filter_type == "my_logs":
        if not current_user:
            return FeedListResponse(items=[], total=0)
        query = query.filter(Post.user_id == current_user.id)
    elif filter_type == "following":
        if not current_user:
            return FeedListResponse(items=[], total=0)
        # Followed user IDs
        followed_ids = (
            db.query(Follow.following_id)
            .filter(Follow.follower_id == current_user.id)
            .subquery()
        )
        query = query.filter(
            or_(
                Post.user_id == current_user.id,
                and_(
                    Post.user_id.in_(followed_ids),
                    Post.publishing_type.in_([PublishingType.PUBLIC, PublishingType.FRIENDS]),
                ),
            )
        )
    elif filter_type == "interests":
        if current_user:
            # Users with common interests
            user_category_ids = (
                db.query(UserInterest.category_id)
                .filter(UserInterest.user_id == current_user.id)
                .subquery()
            )
            matching_user_ids = (
                db.query(UserInterest.user_id)
                .filter(UserInterest.category_id.in_(user_category_ids))
                .subquery()
            )
            query = query.filter(
                or_(
                    Post.user_id == current_user.id,
                    and_(
                        Post.user_id.in_(matching_user_ids),
                        Post.publishing_type == PublishingType.PUBLIC,
                    ),
                )
            )
        else:
            query = query.filter(Post.publishing_type == PublishingType.PUBLIC)
    else:  # "all"
        if current_user:
            query = query.filter(
                or_(
                    Post.user_id == current_user.id,
                    Post.publishing_type == PublishingType.PUBLIC,
                )
            )
        else:
            query = query.filter(Post.publishing_type == PublishingType.PUBLIC)

    total = query.count()
    posts = (
        query.options(joinedload(Post.author), joinedload(Post.attachments))
        .order_by(Post.created_at.desc())
        .offset((page - 1) * size)
        .limit(size)
        .all()
    )

    current_user_id = current_user.id if current_user else None
    bookmarked_ids = get_bookmarked_post_ids(db, current_user_id, [p.id for p in posts])
    items = [_build_post_response(db, p, current_user_id, bookmarked_ids) for p in posts]
    return FeedListResponse(items=items, total=total)


def get_post_by_id(
    db: Session, post_id: UUID, current_user: User | None = None
) -> PostResponse:
    post = (
        db.query(Post)
        .filter(Post.id == post_id, Post.deleted_at.is_(None))
        .options(joinedload(Post.author), joinedload(Post.attachments))
        .first()
    )
    if not post:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Post not found")

    current_user_id = current_user.id if current_user else None
    # Access checks
    if post.publishing_type == PublishingType.PRIVATE:
        if not current_user or post.user_id != current_user.id:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Access denied")

    bookmarked_ids = get_bookmarked_post_ids(db, current_user_id, [post.id])
    return _build_post_response(db, post, current_user_id, bookmarked_ids)


def delete_post(db: Session, post_id: UUID, current_user: User) -> None:
    post = (
        db.query(Post)
        .filter(Post.id == post_id, Post.deleted_at.is_(None))
        .first()
    )
    if not post:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Post not found")

    if post.user_id != current_user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Cannot delete someone else's post")

    db.query(Notification).filter(
        Notification.type == NotificationType.REACTION.value,
        Notification.entity_key == str(post.id),
    ).delete(synchronize_session=False)
    db.delete(post)
    db.commit()


def notify_reaction(
    db: Session, post: Post, current_user: User, reaction_type: ReactionType
) -> None:
    notify(
        db,
        post.user_id,
        NotificationType.REACTION,
        actor_id=current_user.id,
        entity_id=post.id,
        payload={"reaction_type": getattr(reaction_type, "value", str(reaction_type))},
    )


def toggle_reaction(
    db: Session, post_id: UUID, current_user: User, reaction_type: ReactionType
) -> ReactionToggleResponse:
    post = (
        db.query(Post)
        .filter(Post.id == post_id, Post.deleted_at.is_(None))
        .with_for_update()
        .first()
    )
    if not post:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Post not found")

    existing = (
        db.query(PostReaction)
        .filter(
            PostReaction.post_id == post_id,
            PostReaction.user_id == current_user.id,
        )
        .first()
    )

    if existing:
        if existing.reaction_type == reaction_type:
            # Same reaction clicked: remove
            db.delete(existing)
            retract(
                db, post.user_id, NotificationType.REACTION, current_user.id, post.id
            )
            db.commit()
            is_active = False
        else:
            # Different reaction clicked: update to new reaction
            existing.reaction_type = reaction_type
            notify_reaction(db, post, current_user, reaction_type)
            db.commit()
            is_active = True
    else:
        new_reaction = PostReaction(
            post_id=post_id,
            user_id=current_user.id,
            reaction_type=reaction_type,
        )
        db.add(new_reaction)
        notify_reaction(db, post, current_user, reaction_type)
        db.commit()
        is_active = True

    # Recalculate reaction summary
    post_res = _build_post_response(db, post, current_user.id)
    return ReactionToggleResponse(
        post_id=post_id,
        reaction_type=reaction_type,
        is_active=is_active,
        reactions=post_res.reactions,
        user_reactions=post_res.user_reactions,
    )
