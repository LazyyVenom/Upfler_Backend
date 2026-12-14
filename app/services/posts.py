from bisect import bisect_right
from collections.abc import Iterable
from typing import Literal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.enums import PublishingType
from app.models.follows import Follow
from app.models.goals import Goal
from app.models.habits.habit_loggings import HabitLogging
from app.models.habits.habit_templates import HabitTemplate
from app.models.habits.user_habits import UserHabit
from app.models.learnings import Learning
from app.models.levels import Level, LevelCategory
from app.models.notifications import NotificationType
from app.models.posts import AttachmentType, Post, PostAttachment, PostReaction, ReactionType
from app.models.rewards import RewardSource
from app.models.tasks import Task
from app.models.units import Unit
from app.models.user_interests import UserInterest
from app.models.users import User
from app.schemas.social.posts import (
    AuthorInfo,
    FeedListResponse,
    PostAttachmentCreate,
    PostAttachmentResponse,
    PostCreate,
    PostResponse,
    ReactionsSummary,
    ReactionToggleResponse,
    UserReactions,
)
from app.services.blocks import not_blocked_clause
from app.services.bookmarks import get_bookmarked_post_ids
from app.services.comment_visibility import comment_counts
from app.services.mentions import (
    notify_mentions,
    resolve_mentions,
    shown_mentions,
    visible_handles,
)
from app.services.notifications import notify, retract, retract_entity
from app.services.post_visibility import visible_post_clause
from app.services.rewards import award
from app.services.streaks import effective_streak
from app.services.visibility import active_user_clause
from app.utils.dates import local_today
from app.utils.mentions import extract_mentions

FeedFilter = Literal["all", "interests", "following", "my_logs"]

PUBLISHING_RANK = {
    PublishingType.PRIVATE: 0,
    PublishingType.FRIENDS: 1,
    PublishingType.PUBLIC: 2,
}
UNAVAILABLE_LEARNING = {"title": None, "takeaway": None, "category": None, "unavailable": True}
LEARNING_TOO_PRIVATE = (
    "This learning is more private than the post. Change its visibility or pick another one."
)


def learning_shareable(learning: Learning | None, post_type: PublishingType) -> bool:
    return (
        learning is not None
        and learning.deleted_at is None
        and PUBLISHING_RANK[learning.publishing_type] >= PUBLISHING_RANK[post_type]
    )


def learning_snapshot(learning: Learning | None, post_type: PublishingType) -> dict:
    if not learning_shareable(learning, post_type):
        return dict(UNAVAILABLE_LEARNING)
    return {
        "title": learning.title,
        "takeaway": learning.takeaway,
        "category": learning.category,
    }


def refresh_learning_snapshots(db: Session, learning: Learning) -> None:
    rows = (
        db.query(PostAttachment, Post.publishing_type)
        .join(Post, Post.id == PostAttachment.post_id)
        .filter(PostAttachment.learning_id == learning.id)
        .all()
    )
    for attachment, post_type in rows:
        attachment.snapshot_data = learning_snapshot(learning, post_type)


def _attachment_response(attachment: PostAttachment, post: Post) -> PostAttachmentResponse:
    response = PostAttachmentResponse.model_validate(attachment)
    if attachment.attachment_type != AttachmentType.LEARNING:
        return response
    if learning_shareable(attachment.learning, post.publishing_type):
        return response
    return response.model_copy(
        update={"learning_id": None, "snapshot_data": dict(UNAVAILABLE_LEARNING)}
    )


class _LevelLookup:
    def __init__(self, db: Session):
        levels = db.query(Level).order_by(Level.required_xp.asc()).all()
        self._thresholds = [level.required_xp for level in levels]
        self._levels = levels

    def __call__(self, xp: int | None) -> tuple[int, str]:
        index = bisect_right(self._thresholds, xp or 0) - 1
        if index < 0:
            return 0, LevelCategory.STRAY.value.title()
        level = self._levels[index]
        return level.level_number, level.level_category.value.title()


def author_info(author: User, level_of: _LevelLookup) -> AuthorInfo:
    avatar = author.user_avatar
    level, tier = level_of(author.xp_points)
    return AuthorInfo(
        username=author.username,
        name=author.name,
        avatar_url=avatar.svg_data if avatar and avatar.svg_data else None,
        level=level,
        tier_name=tier,
    )


def build_author_info(db: Session, author: User) -> AuthorInfo:
    return author_info(author, _LevelLookup(db))


def _reaction_state(
    db: Session, post_ids: list[UUID], viewer_id: UUID | None
) -> tuple[dict[UUID, dict[ReactionType, int]], dict[UUID, set[ReactionType]]]:
    counts: dict[UUID, dict[ReactionType, int]] = {pid: {} for pid in post_ids}
    mine: dict[UUID, set[ReactionType]] = {pid: set() for pid in post_ids}
    if not post_ids:
        return counts, mine
    rows = (
        db.query(PostReaction.post_id, PostReaction.reaction_type, func.count())
        .join(User, User.id == PostReaction.user_id)
        .filter(
            PostReaction.post_id.in_(post_ids),
            active_user_clause(),
            not_blocked_clause(viewer_id, PostReaction.user_id),
        )
        .group_by(PostReaction.post_id, PostReaction.reaction_type)
        .all()
    )
    for post_id, reaction_type, total in rows:
        counts[post_id][reaction_type] = total
    if viewer_id:
        own = (
            db.query(PostReaction.post_id, PostReaction.reaction_type)
            .filter(PostReaction.post_id.in_(post_ids), PostReaction.user_id == viewer_id)
            .all()
        )
        for post_id, reaction_type in own:
            mine[post_id].add(reaction_type)
    return counts, mine


def _summaries(
    counts: dict[ReactionType, int], mine: set[ReactionType]
) -> tuple[ReactionsSummary, UserReactions]:
    return (
        ReactionsSummary(
            fire=counts.get(ReactionType.FIRE, 0),
            clap=counts.get(ReactionType.CLAP, 0),
            rocket=counts.get(ReactionType.ROCKET, 0),
            inspired=counts.get(ReactionType.INSPIRED, 0),
        ),
        UserReactions(
            fire=ReactionType.FIRE in mine,
            clap=ReactionType.CLAP in mine,
            rocket=ReactionType.ROCKET in mine,
            inspired=ReactionType.INSPIRED in mine,
        ),
    )


def _build_post_responses(
    db: Session, posts: Iterable[Post], viewer_id: UUID | None
) -> list[PostResponse]:
    posts = list(posts)
    post_ids = [post.id for post in posts]
    level_of = _LevelLookup(db)
    counts, mine = _reaction_state(db, post_ids, viewer_id)
    bookmarked_ids = get_bookmarked_post_ids(db, viewer_id, post_ids)
    comments = comment_counts(db, post_ids, viewer_id)
    handles = visible_handles(db, (post.mentions for post in posts), viewer_id)

    responses = []
    for post in posts:
        author = post.author
        reactions, user_reactions = _summaries(counts[post.id], mine[post.id])
        responses.append(
            PostResponse(
                id=post.id,
                user_id=post.user_id,
                title=post.title,
                content=post.content,
                publishing_type=post.publishing_type,
                created_at=post.created_at,
                updated_at=post.updated_at,
                attachments=[_attachment_response(att, post) for att in post.attachments],
                author=author_info(author, level_of),
                reactions=reactions,
                user_reactions=user_reactions,
                is_bookmarked=post.id in bookmarked_ids,
                comments_count=comments.get(post.id, 0),
                mentions=shown_mentions(post.mentions, handles),
            )
        )
    return responses


def _post_loader(db: Session):
    return db.query(Post).options(
        joinedload(Post.author).joinedload(User.user_avatar),
        selectinload(Post.attachments).selectinload(PostAttachment.learning),
    )


def _owned_or_422(db: Session, model, row_id: UUID, user_id: UUID, label: str):
    row = db.query(model).filter(model.id == row_id, model.user_id == user_id).first()
    if row is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Invalid {label}")
    return row


def _habit_log_snapshot(db: Session, user: User, log: HabitLogging) -> dict:
    row = (
        db.query(
            HabitTemplate.name,
            Unit.abbreviation,
            UserHabit.target_value,
            UserHabit.current_streak_count,
            UserHabit.last_completed_period,
            UserHabit.target_type,
        )
        .select_from(HabitTemplate)
        .outerjoin(Unit, Unit.id == HabitTemplate.unit_id)
        .outerjoin(
            UserHabit,
            (UserHabit.template_id == HabitTemplate.id) & (UserHabit.user_id == log.user_id),
        )
        .filter(HabitTemplate.id == log.template_id)
        .first()
    )
    streak = None
    if row and row.current_streak_count is not None:
        streak = effective_streak(
            row.current_streak_count,
            row.last_completed_period,
            local_today(user.timezone),
            row.target_type,
        )
    return {
        "habit_id": str(log.template_id),
        "habit_name": row.name if row else None,
        "logged_value": log.value,
        "target_value": row.target_value if row else None,
        "unit": row.abbreviation if row else None,
        "streak_days": streak,
        "date": log.date.isoformat(),
    }


def _build_attachment(
    db: Session,
    user: User,
    post_id: UUID,
    data: PostAttachmentCreate,
    publishing_type: PublishingType,
) -> PostAttachment:
    attachment = PostAttachment(post_id=post_id, attachment_type=data.attachment_type)
    if data.attachment_type == AttachmentType.HABIT_LOG:
        log = _owned_or_422(db, HabitLogging, data.habit_log_id, user.id, "habit_log_id")
        attachment.habit_log_id = log.id
        attachment.snapshot_data = _habit_log_snapshot(db, user, log)
    elif data.attachment_type == AttachmentType.LEARNING:
        if data.new_learning:
            learning = Learning(
                user_id=user.id,
                title=data.new_learning.title,
                takeaway=data.new_learning.takeaway,
                category=data.new_learning.category,
                publishing_type=publishing_type,
            )
            db.add(learning)
            db.flush()
            award(db, user, RewardSource.LEARNING_CREATE, str(learning.id))
        else:
            learning = _owned_or_422(db, Learning, data.learning_id, user.id, "learning_id")
            if learning.deleted_at is not None:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Invalid learning_id")
            if not learning_shareable(learning, publishing_type):
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, LEARNING_TOO_PRIVATE)
        attachment.learning_id = learning.id
        attachment.snapshot_data = learning_snapshot(learning, publishing_type)
    elif data.attachment_type == AttachmentType.GOAL:
        goal = _owned_or_422(db, Goal, data.goal_id, user.id, "goal_id")
        attachment.goal_id = goal.id
        attachment.snapshot_data = {"goal_id": str(goal.id), "title": goal.title}
    else:
        task = _owned_or_422(db, Task, data.task_id, user.id, "task_id")
        attachment.task_id = task.id
        attachment.snapshot_data = {
            "task_id": str(task.id),
            "title": task.title,
            "completed": bool(task.completed),
        }
    return attachment


def create_post(db: Session, current_user: User, data: PostCreate) -> PostResponse:
    mentioned = resolve_mentions(db, extract_mentions(data.content))
    post = Post(
        user_id=current_user.id,
        title=data.title,
        content=data.content,
        mentions=[user.username for user in mentioned],
        publishing_type=data.publishing_type,
    )
    db.add(post)
    db.flush()

    for att_data in data.attachments:
        db.add(_build_attachment(db, current_user, post.id, att_data, data.publishing_type))
    notify_mentions(
        db, post=post, actor=current_user, users=mentioned, comment_id=None, text=data.content
    )

    db.commit()
    return get_post_by_id(db, post.id, current_user)


def get_feed(
    db: Session,
    current_user: User | None = None,
    filter_type: FeedFilter = "all",
    page: int = 1,
    size: int = 20,
) -> FeedListResponse:
    viewer_id = current_user.id if current_user else None
    query = _post_loader(db).filter(visible_post_clause(viewer_id))

    if filter_type in ("my_logs", "following") and viewer_id is None:
        return FeedListResponse(items=[], total=0)

    if filter_type == "my_logs":
        query = query.filter(Post.user_id == viewer_id)
    elif filter_type == "following":
        followed_ids = db.query(Follow.following_id).filter(Follow.follower_id == viewer_id)
        query = query.filter(or_(Post.user_id == viewer_id, Post.user_id.in_(followed_ids)))
    elif filter_type == "interests" and viewer_id is not None:
        category_ids = db.query(UserInterest.category_id).filter(UserInterest.user_id == viewer_id)
        matching_user_ids = db.query(UserInterest.user_id).filter(
            UserInterest.category_id.in_(category_ids)
        )
        query = query.filter(or_(Post.user_id == viewer_id, Post.user_id.in_(matching_user_ids)))

    total = query.count()
    posts = (
        query.order_by(Post.created_at.desc(), Post.id).offset((page - 1) * size).limit(size).all()
    )
    return FeedListResponse(items=_build_post_responses(db, posts, viewer_id), total=total)


def get_user_posts(
    db: Session,
    username: str,
    current_user: User | None = None,
    page: int = 1,
    size: int = 20,
    exclude_post_id: UUID | None = None,
) -> FeedListResponse:
    viewer_id = current_user.id if current_user else None
    author_id = (
        db.query(User.id)
        .filter(
            User.username == username,
            active_user_clause(),
            not_blocked_clause(viewer_id, User.id),
        )
        .scalar()
    )
    if author_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")

    query = _post_loader(db).filter(visible_post_clause(viewer_id), Post.user_id == author_id)
    if exclude_post_id is not None:
        query = query.filter(Post.id != exclude_post_id)

    total = query.count()
    posts = (
        query.order_by(Post.created_at.desc(), Post.id).offset((page - 1) * size).limit(size).all()
    )
    return FeedListResponse(items=_build_post_responses(db, posts, viewer_id), total=total)


def _visible_post_or_404(db: Session, post_id: UUID, viewer_id: UUID | None) -> Post:
    post = _post_loader(db).filter(Post.id == post_id, visible_post_clause(viewer_id)).first()
    if not post:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Post not found")
    return post


def get_post_by_id(db: Session, post_id: UUID, current_user: User | None = None) -> PostResponse:
    viewer_id = current_user.id if current_user else None
    post = _visible_post_or_404(db, post_id, viewer_id)
    return _build_post_responses(db, [post], viewer_id)[0]


def delete_post(db: Session, post_id: UUID, current_user: User) -> None:
    post = (
        db.query(Post)
        .filter(
            Post.id == post_id,
            Post.user_id == current_user.id,
            Post.deleted_at.is_(None),
        )
        .with_for_update()
        .first()
    )
    if not post:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Post not found")

    post.deleted_at = func.now()
    retract_entity(db, current_user.id, NotificationType.REACTION, post.id)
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
        payload={"reaction_type": reaction_type.value},
    )


def _apply_reaction(
    db: Session, post: Post, current_user: User, reaction_type: ReactionType
) -> bool:
    db.execute(
        select(
            func.pg_advisory_xact_lock(
                func.hashtextextended(f"reaction:{post.id}:{current_user.id}", 0)
            )
        )
    )
    existing = (
        db.query(PostReaction)
        .filter(PostReaction.post_id == post.id, PostReaction.user_id == current_user.id)
        .first()
    )
    if existing is None:
        db.add(PostReaction(post_id=post.id, user_id=current_user.id, reaction_type=reaction_type))
        notify_reaction(db, post, current_user, reaction_type)
        return True
    if existing.reaction_type == reaction_type:
        db.delete(existing)
        retract(db, post.user_id, NotificationType.REACTION, current_user.id, post.id)
        return False
    existing.reaction_type = reaction_type
    notify_reaction(db, post, current_user, reaction_type)
    return True


def toggle_reaction(
    db: Session, post_id: UUID, current_user: User, reaction_type: ReactionType
) -> ReactionToggleResponse:
    post = _visible_post_or_404(db, post_id, current_user.id)
    is_active = _apply_reaction(db, post, current_user, reaction_type)
    db.commit()

    counts, mine = _reaction_state(db, [post.id], current_user.id)
    reactions, user_reactions = _summaries(counts[post.id], mine[post.id])
    return ReactionToggleResponse(
        post_id=post_id,
        reaction_type=reaction_type,
        is_active=is_active,
        reactions=reactions,
        user_reactions=user_reactions,
    )
