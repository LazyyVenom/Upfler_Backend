from bisect import bisect_right
from datetime import date, datetime, time, timedelta

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.models.avatars import UserAvatar
from app.models.enums import PublishingType, TargetType
from app.models.follows import Follow
from app.models.habits.user_habits import UserHabit
from app.models.learnings import Learning
from app.models.levels import Level
from app.models.rewards import RewardEvent
from app.models.tasks import Task
from app.models.users import User
from app.schemas.leaderboards import (
    LeaderboardCategory,
    LeaderboardPeriod,
    LeaderboardScope,
)
from app.services.streaks import period_start, previous_period
from app.services.visibility import active_user_clause
from app.utils.dates import local_today, resolve_zone


def _period_start(period: LeaderboardPeriod, today: date) -> date | None:
    if period == LeaderboardPeriod.WEEK:
        return today - timedelta(days=today.weekday())
    if period == LeaderboardPeriod.MONTH:
        return today.replace(day=1)
    return None


def _score_query(category: LeaderboardCategory, period: LeaderboardPeriod, user: User):
    today = local_today(user.timezone)
    start_day = _period_start(period, today)
    start = (
        datetime.combine(start_day, time.min, tzinfo=resolve_zone(user.timezone))
        if start_day
        else None
    )

    if category == LeaderboardCategory.XP:
        if start is None:
            return select(User.id.label("user_id"), User.xp_points.label("score"))
        query = select(
            RewardEvent.user_id.label("user_id"), func.sum(RewardEvent.xp).label("score")
        ).where(RewardEvent.created_at >= start)
        return query.group_by(RewardEvent.user_id)

    if category == LeaderboardCategory.TASKS:
        query = select(Task.user_id.label("user_id"), func.count(Task.id).label("score")).where(
            Task.completed.is_(True)
        )
        if start is not None:
            query = query.where(Task.completed_at >= start)
        return query.group_by(Task.user_id)

    if category == LeaderboardCategory.LEARNINGS:
        query = select(
            Learning.user_id.label("user_id"), func.count(Learning.id).label("score")
        ).where(Learning.deleted_at.is_(None))
        if start is not None:
            query = query.where(Learning.created_at >= start)
        return query.group_by(Learning.user_id)

    fresh = or_(
        *(
            and_(
                UserHabit.target_type == target_type,
                UserHabit.last_completed_period
                >= previous_period(period_start(today, target_type), target_type),
            )
            for target_type in TargetType
        )
    )
    return (
        select(
            UserHabit.user_id.label("user_id"),
            func.max(UserHabit.current_streak_count).label("score"),
        )
        .where(UserHabit.publishing_type == PublishingType.PUBLIC, fresh)
        .group_by(UserHabit.user_id)
    )


def _level_number(level_floors: list[tuple[int, int]], xp: int) -> int:
    thresholds = [required for required, _ in level_floors]
    index = bisect_right(thresholds, xp or 0)
    return level_floors[index - 1][1] if index else 0


def get_leaderboard(
    db: Session,
    user: User,
    category: LeaderboardCategory,
    period: LeaderboardPeriod,
    scope: LeaderboardScope,
    page: int,
    size: int,
) -> dict:
    scores = _score_query(category, period, user).subquery()
    ranked_query = (
        select(
            User.id.label("user_id"),
            User.username.label("username"),
            User.first_name.label("first_name"),
            User.last_name.label("last_name"),
            User.xp_points.label("xp_points"),
            scores.c.score.label("score"),
            func.rank().over(order_by=(scores.c.score.desc(), User.username.asc())).label("rank"),
        )
        .join(scores, scores.c.user_id == User.id)
        .where(
            active_user_clause(),
            scores.c.score > 0,
        )
    )
    if scope == LeaderboardScope.FOLLOWING:
        followed = select(Follow.following_id).where(Follow.follower_id == user.id)
        ranked_query = ranked_query.where(User.id.in_(followed) | (User.id == user.id))
    ranked = ranked_query.subquery()

    total = db.execute(select(func.count()).select_from(ranked)).scalar_one()
    rows = db.execute(
        select(ranked, UserAvatar.svg_data.label("avatar_url"))
        .outerjoin(UserAvatar, UserAvatar.user_id == ranked.c.user_id)
        .order_by(ranked.c.rank, ranked.c.username)
        .offset((page - 1) * size)
        .limit(size)
    ).all()
    me_row = db.execute(
        select(ranked.c.rank, ranked.c.score).where(ranked.c.user_id == user.id)
    ).first()

    level_floors = [
        (required, number)
        for required, number in db.execute(
            select(Level.required_xp, Level.level_number).order_by(Level.required_xp)
        ).all()
    ]

    items = [
        {
            "rank": row.rank,
            "username": row.username,
            "name": " ".join(part for part in (row.first_name, row.last_name) if part),
            "avatar_url": row.avatar_url,
            "level": _level_number(level_floors, row.xp_points),
            "score": int(row.score),
        }
        for row in rows
    ]
    me = {"rank": me_row.rank, "score": int(me_row.score)} if me_row else None
    return {"items": items, "total": total, "me": me}
