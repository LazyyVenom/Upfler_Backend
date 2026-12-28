from collections import defaultdict
from datetime import date, timedelta
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import and_, case, exists, func, literal, or_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from sqlalchemy.orm.query import RowReturningQuery

from app.models.bookmarks import Bookmark, BookmarkTarget
from app.models.categories import Category
from app.models.enums import PublishingType, TargetType
from app.models.follows import Follow
from app.models.habits.habit_log_requests import HabitLogRequest
from app.models.habits.habit_loggings import HabitLogging, Status
from app.models.habits.habit_templates import HabitTemplate
from app.models.habits.user_habits import UserHabit
from app.models.icons import Icon
from app.models.rewards import RewardEvent, RewardSource
from app.models.units import Unit
from app.models.users import User
from app.schemas.habits import (
    HabitLogPostRequest,
    HabitTemplatePatchRequest,
    HabitTemplatePostRequest,
    LogMode,
    TakeHabitRequest,
)
from app.schemas.rewards import RewardSummary
from app.services.blocks import not_blocked_clause
from app.services.rewards import award, revoke
from app.services.streaks import effective_streak, next_period, period_start, recompute_streak
from app.services.visibility import active_user_clause
from app.utils.dates import local_today

MAX_BACKFILL_DAYS = 30
MAX_ACTIVE_HABITS = 30
REWARD_WINDOW_DAYS = 1


def get_user_habit_progress(db: Session, user: User) -> RowReturningQuery:
    today = local_today(user.timezone)
    week_start = period_start(today, TargetType.WEEKLY)
    month_start = period_start(today, TargetType.MONTHLY)

    value_expr = func.coalesce(
        func.sum(
            case(
                (
                    and_(
                        UserHabit.target_type == TargetType.DAILY,
                        HabitLogging.date == today,
                    ),
                    HabitLogging.value,
                ),
                (
                    and_(
                        UserHabit.target_type == TargetType.WEEKLY,
                        HabitLogging.date >= week_start,
                    ),
                    HabitLogging.value,
                ),
                (
                    and_(
                        UserHabit.target_type == TargetType.MONTHLY,
                        HabitLogging.date >= month_start,
                    ),
                    HabitLogging.value,
                ),
                else_=None,
            )
        ),
        0,
    ).label("value")

    query = (
        db.query(
            HabitTemplate.id.label("template_id"),
            HabitTemplate.name.label("name"),
            value_expr,
            func.coalesce(UserHabit.current_streak_count, 0).label("streak"),
            func.coalesce(UserHabit.target_value, 0).label("target_value"),
            Unit.name.label("unit_name"),
            Unit.abbreviation.label("unit_abbreviation"),
            func.coalesce(Unit.min_value, 0).label("min_value"),
            UserHabit.target_type.label("target_type"),
            UserHabit.publishing_type.label("publishing_type"),
            UserHabit.last_completed_period.label("last_completed_period"),
        )
        .join(HabitTemplate, UserHabit.template_id == HabitTemplate.id)
        .outerjoin(
            HabitLogging,
            and_(
                HabitLogging.template_id == UserHabit.template_id,
                HabitLogging.user_id == UserHabit.user_id,
                HabitLogging.date >= min(week_start, month_start),
            ),
        )
        .outerjoin(Unit, HabitTemplate.unit_id == Unit.id)
        .filter(UserHabit.user_id == user.id)
        .group_by(
            HabitTemplate.id,
            HabitTemplate.name,
            UserHabit.current_streak_count,
            UserHabit.target_value,
            Unit.name,
            Unit.abbreviation,
            Unit.min_value,
            UserHabit.target_type,
            UserHabit.publishing_type,
            UserHabit.last_completed_period,
        )
    )
    return query


def adjust_streaks(items: list[dict], today: date) -> None:
    for item in items:
        item["streak"] = effective_streak(
            item["streak"], item["last_completed_period"], today, item["target_type"]
        )


def list_habit_progress(db: Session, user: User) -> list[dict]:
    items = [row._asdict() for row in get_user_habit_progress(db, user).all()]
    adjust_streaks(items, local_today(user.timezone))
    return items


def build_template_query(db: Session, viewer_id: UUID | None = None) -> RowReturningQuery:
    is_owner = (
        case((HabitTemplate.creator_id == viewer_id, True), else_=False)
        if viewer_id
        else literal(False)
    )
    return (
        db.query(
            HabitTemplate.id,
            HabitTemplate.category_id,
            Category.name.label("category_name"),
            HabitTemplate.name,
            Icon.url.label("icon_url"),
            HabitTemplate.habit_type,
            HabitTemplate.unit_id,
            Unit.name.label("unit_name"),
            Unit.abbreviation.label("unit_abbreviation"),
            is_owner.label("is_owner"),
        )
        .join(Category, HabitTemplate.category_id == Category.id)
        .outerjoin(Icon, HabitTemplate.icon_id == Icon.id)
        .join(Unit, HabitTemplate.unit_id == Unit.id)
    )


def visible_templates(db: Session, user_id: UUID | None) -> RowReturningQuery:
    if user_id is None:
        return build_template_query(db).filter(HabitTemplate.is_approved.is_(True))
    return build_template_query(db, user_id).filter(
        or_(HabitTemplate.is_approved.is_(True), HabitTemplate.creator_id == user_id)
    )


def get_user_habit_templates(
    db: Session, user_id: UUID, approved_only: bool = False, viewer_id: UUID | None = None
) -> RowReturningQuery:
    query = build_template_query(db, viewer_id).filter(HabitTemplate.creator_id == user_id)
    if approved_only:
        query = query.filter(HabitTemplate.is_approved.is_(True))
    return query.order_by(HabitTemplate.name, HabitTemplate.id)


def get_user_habit(db: Session, user_id: UUID, template_id: UUID) -> UserHabit:
    user_habit = (
        db.query(UserHabit)
        .filter(UserHabit.user_id == user_id, UserHabit.template_id == template_id)
        .first()
    )
    if not user_habit:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Habit not found for user")
    return user_habit


def check_habit_access(
    db: Session,
    user_id: UUID,
    template_id: UUID,
    mine: bool = False,
    is_friend: bool = False,
) -> UserHabit:
    user_habit = (
        db.query(UserHabit)
        .filter(UserHabit.user_id == user_id, UserHabit.template_id == template_id)
        .first()
    )
    if user_habit and (
        mine
        or user_habit.publishing_type == PublishingType.PUBLIC
        or (user_habit.publishing_type == PublishingType.FRIENDS and is_friend)
    ):
        return user_habit
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Habit not found")


def resolve_status(value: float, target_value: float) -> Status:
    if target_value and value >= target_value:
        return Status.COMPLETE
    return Status.INCOMPLETE


def lock_user_habit(db: Session, user_id: UUID, template_id: UUID) -> UserHabit:
    user_habit = (
        db.query(UserHabit)
        .filter(UserHabit.user_id == user_id, UserHabit.template_id == template_id)
        .with_for_update()
        .populate_existing()
        .first()
    )
    if not user_habit:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Habit not found for user")
    return user_habit


def _sync_period(db: Session, user_habit: UserHabit, day: date) -> bool:
    start = period_start(day, user_habit.target_type)
    end = next_period(start, user_habit.target_type)
    logs = (
        db.query(HabitLogging)
        .filter(
            HabitLogging.user_id == user_habit.user_id,
            HabitLogging.template_id == user_habit.template_id,
            HabitLogging.date >= start,
            HabitLogging.date < end,
        )
        .with_for_update()
        .populate_existing()
        .all()
    )
    period_status = resolve_status(sum(log.value for log in logs), user_habit.target_value)
    for log in logs:
        log.status = period_status
    return period_status == Status.COMPLETE


def refresh_log_statuses(db: Session, user_habit: UserHabit) -> None:
    logs = (
        db.query(HabitLogging)
        .filter(
            HabitLogging.user_id == user_habit.user_id,
            HabitLogging.template_id == user_habit.template_id,
        )
        .with_for_update()
        .populate_existing()
        .all()
    )
    totals: dict[date, float] = defaultdict(float)
    for log in logs:
        totals[period_start(log.date, user_habit.target_type)] += log.value
    for log in logs:
        log.status = resolve_status(
            totals[period_start(log.date, user_habit.target_type)], user_habit.target_value
        )


def _reward_ids(user_habit: UserHabit, day: date, log_id: UUID) -> tuple[str, str]:
    start = period_start(day, user_habit.target_type)
    streak_id = f"{user_habit.template_id}:{start.isoformat()}"
    if user_habit.target_type == TargetType.DAILY:
        return str(log_id), streak_id
    return f"{user_habit.template_id}:{user_habit.target_type.value}:{start.isoformat()}", streak_id


def _revoke_period(db: Session, user: User, user_habit: UserHabit, day: date, log_id: UUID) -> None:
    complete_id, streak_id = _reward_ids(user_habit, day, log_id)
    revoke(db, user, RewardSource.HABIT_COMPLETE, complete_id)
    if complete_id != str(log_id):
        revoke(db, user, RewardSource.HABIT_COMPLETE, str(log_id))
    revoke(db, user, RewardSource.STREAK_DAY, streak_id)


def _existing_request_log(
    db: Session, user: User, client_request_id: UUID | None
) -> HabitLogging | None:
    if client_request_id is None:
        return None
    return (
        db.query(HabitLogging)
        .join(HabitLogRequest, HabitLogRequest.log_id == HabitLogging.id)
        .filter(
            HabitLogRequest.user_id == user.id,
            HabitLogRequest.client_request_id == client_request_id,
        )
        .first()
    )


def apply_log(
    db: Session, user: User, request: HabitLogPostRequest
) -> tuple[HabitLogging, RewardSummary | None]:
    user_habit = lock_user_habit(db, user.id, request.template_id)
    existing = _existing_request_log(db, user, request.client_request_id)
    if existing:
        return existing, None
    statement = insert(HabitLogging).values(
        user_id=user.id,
        template_id=request.template_id,
        value=max(request.value, 0),
        date=request.date,
        log_note=request.log_note,
        status=Status.INCOMPLETE,
    )
    if request.mode == LogMode.INCREMENT:
        new_value = func.greatest(HabitLogging.value + request.value, 0)
    else:
        new_value = statement.excluded.value
    statement = statement.on_conflict_do_update(
        constraint="template_user_date_uc",
        set_={
            "value": new_value,
            "log_note": func.coalesce(statement.excluded.log_note, HabitLogging.log_note),
        },
    ).returning(HabitLogging.id)
    log_id = db.execute(statement).scalar_one()
    if request.client_request_id:
        db.execute(
            insert(HabitLogRequest)
            .values(
                user_id=user.id,
                client_request_id=request.client_request_id,
                log_id=log_id,
            )
            .on_conflict_do_nothing()
        )
    complete = _sync_period(db, user_habit, request.date)
    log = db.get(HabitLogging, log_id)
    today = local_today(user.timezone)
    recompute_streak(db, user_habit, today)
    rewards = None
    if complete:
        complete_id, streak_id = _reward_ids(user_habit, log.date, log.id)
        if log.date >= today - timedelta(days=REWARD_WINDOW_DAYS):
            rewards = award(db, user, RewardSource.HABIT_COMPLETE, complete_id)
        if user_habit.current_streak_count >= 2 and log.date == today:
            award(db, user, RewardSource.STREAK_DAY, streak_id)
    else:
        _revoke_period(db, user, user_habit, log.date, log.id)
    return log, rewards


def log_habit(
    db: Session, user: User, request: HabitLogPostRequest
) -> tuple[HabitLogging, RewardSummary | None]:
    today = local_today(user.timezone)
    if request.date > today:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Log date cannot be in the future"
        )
    if request.date < today - timedelta(days=MAX_BACKFILL_DAYS):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Log date cannot be more than {MAX_BACKFILL_DAYS} days ago",
        )
    log, rewards = apply_log(db, user, request)
    db.commit()
    db.refresh(log)
    return log, rewards


def list_habit_logs(
    db: Session,
    user_id: UUID,
    template_id: UUID | None,
    from_date: date | None,
    to_date: date | None,
) -> list[HabitLogging]:
    query = db.query(HabitLogging).filter(HabitLogging.user_id == user_id)
    if template_id:
        query = query.filter(HabitLogging.template_id == template_id)
    if from_date:
        query = query.filter(HabitLogging.date >= from_date)
    if to_date:
        query = query.filter(HabitLogging.date <= to_date)
    return query.order_by(HabitLogging.date.desc()).limit(366).all()


def delete_habit_log(db: Session, user: User, log_id: UUID) -> None:
    template_id = (
        db.query(HabitLogging.template_id)
        .filter(HabitLogging.id == log_id, HabitLogging.user_id == user.id)
        .scalar()
    )
    if not template_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Log not found")
    user_habit = lock_user_habit(db, user.id, template_id)
    log = (
        db.query(HabitLogging)
        .filter(HabitLogging.id == log_id, HabitLogging.user_id == user.id)
        .with_for_update()
        .populate_existing()
        .first()
    )
    if not log:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Log not found")
    log_date = log.date
    db.delete(log)
    db.flush()
    if not _sync_period(db, user_habit, log_date):
        _revoke_period(db, user, user_habit, log_date, log_id)
    recompute_streak(db, user_habit, local_today(user.timezone))
    db.commit()


def search_templates(
    db: Session,
    user_id: UUID | None,
    category_id: UUID | None = None,
    search_query: str | None = None,
) -> RowReturningQuery:
    query = visible_templates(db, user_id)

    if category_id:
        query = query.filter(HabitTemplate.category_id == category_id)

    if search_query:
        escaped = search_query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        query = query.filter(HabitTemplate.name.ilike(f"{escaped}%", escape="\\"))

    return query.order_by(HabitTemplate.name)


def _tracked_where_visible(viewer_id: UUID):
    follows_them = exists().where(
        Follow.follower_id == viewer_id, Follow.following_id == UserHabit.user_id
    )
    follows_viewer = exists().where(
        Follow.follower_id == UserHabit.user_id, Follow.following_id == viewer_id
    )
    shown_to_viewer = and_(
        active_user_clause(),
        not_blocked_clause(viewer_id, UserHabit.user_id),
        or_(
            UserHabit.publishing_type == PublishingType.PUBLIC,
            and_(
                UserHabit.publishing_type == PublishingType.FRIENDS,
                follows_them,
                follows_viewer,
            ),
        ),
    )
    return exists().where(
        UserHabit.template_id == HabitTemplate.id,
        UserHabit.is_active.is_(True),
        User.id == UserHabit.user_id,
        or_(UserHabit.user_id == viewer_id, shown_to_viewer),
    )


def get_template_or_404(db: Session, template_id: UUID, user_id: UUID | None):
    allowed = HabitTemplate.is_approved.is_(True)
    if user_id is not None:
        allowed = or_(allowed, HabitTemplate.creator_id == user_id, _tracked_where_visible(user_id))
    template = (
        build_template_query(db, user_id).filter(HabitTemplate.id == template_id, allowed).first()
    )
    if not template:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Habit template not found")
    return template


def create_template(
    db: Session, creator_id: UUID, request: HabitTemplatePostRequest
) -> HabitTemplate:
    if not db.query(Category.id).filter(Category.id == request.category_id).first():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Category not found")

    if not db.query(Unit.id).filter(Unit.id == request.unit_id).first():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unit not found")

    if request.icon_id and not db.query(Icon.id).filter(Icon.id == request.icon_id).first():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Icon not found")

    template = HabitTemplate(
        category_id=request.category_id,
        creator_id=creator_id,
        name=request.name,
        icon_id=request.icon_id,
        habit_type=request.habit_type,
        unit_id=request.unit_id,
    )
    db.add(template)
    db.commit()
    db.refresh(template)
    return template


def _window_logs(db: Session, user_id: UUID, template_id: UUID, today: date) -> list[HabitLogging]:
    return (
        db.query(HabitLogging)
        .filter(
            HabitLogging.user_id == user_id,
            HabitLogging.template_id == template_id,
            HabitLogging.date >= today - timedelta(days=REWARD_WINDOW_DAYS),
            HabitLogging.date <= today,
        )
        .order_by(HabitLogging.date)
        .all()
    )


def _revoke_window_rewards(
    db: Session, user: User, user_habit: UserHabit, logs: list[HabitLogging]
) -> None:
    for log in logs:
        complete_id, streak_id = _reward_ids(user_habit, log.date, log.id)
        revoke(db, user, RewardSource.HABIT_COMPLETE, complete_id)
        revoke(db, user, RewardSource.STREAK_DAY, streak_id)


def _award_window_rewards(
    db: Session, user: User, user_habit: UserHabit, logs: list[HabitLogging], today: date
) -> None:
    for log in logs:
        if log.status != Status.COMPLETE:
            continue
        complete_id, streak_id = _reward_ids(user_habit, log.date, log.id)
        award(db, user, RewardSource.HABIT_COMPLETE, complete_id)
        if user_habit.current_streak_count >= 2 and log.date == today:
            award(db, user, RewardSource.STREAK_DAY, streak_id)


def _ensure_habit_slot(db: Session, user: User) -> None:
    db.refresh(user, with_for_update={"key_share": True})
    active = (
        db.query(func.count(UserHabit.id))
        .filter(UserHabit.user_id == user.id, UserHabit.is_active.is_(True))
        .scalar()
    )
    if active >= MAX_ACTIVE_HABITS:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"You can have at most {MAX_ACTIVE_HABITS} active habits"
        )


def take_template(db: Session, user: User, request: TakeHabitRequest) -> None:
    get_template_or_404(db, request.template_id, user.id)
    today = local_today(user.timezone)
    previous = (
        db.query(UserHabit)
        .filter(UserHabit.user_id == user.id, UserHabit.template_id == request.template_id)
        .with_for_update()
        .populate_existing()
        .first()
    )
    if previous:
        _revoke_window_rewards(
            db, user, previous, _window_logs(db, user.id, request.template_id, today)
        )
    else:
        _ensure_habit_slot(db, user)
    db.execute(
        insert(UserHabit)
        .values(
            user_id=user.id,
            template_id=request.template_id,
            publishing_type=request.publishing_type,
            target_value=request.target_value,
            target_type=request.target_type,
            is_active=True,
        )
        .on_conflict_do_update(
            constraint="template_user_uc",
            set_={
                "publishing_type": request.publishing_type,
                "target_value": request.target_value,
                "target_type": request.target_type,
                "is_active": True,
            },
        )
    )
    user_habit = lock_user_habit(db, user.id, request.template_id)
    refresh_log_statuses(db, user_habit)
    recompute_streak(db, user_habit, today)
    if previous:
        _award_window_rewards(
            db, user, user_habit, _window_logs(db, user.id, request.template_id, today), today
        )
    db.commit()


def list_units(db: Session) -> list[Unit]:
    return db.query(Unit).order_by(Unit.name).all()


def _purge_user_habit(db: Session, user: User, user_habit: UserHabit) -> None:
    template_id = user_habit.template_id
    logs = (
        db.query(HabitLogging)
        .filter(
            HabitLogging.user_id == user.id,
            HabitLogging.template_id == template_id,
        )
        .with_for_update()
        .all()
    )
    log_ids = [str(log.id) for log in logs]
    events = (
        db.query(RewardEvent.source_type, RewardEvent.source_id)
        .filter(
            RewardEvent.user_id == user.id,
            RewardEvent.revoked_at.is_(None),
            RewardEvent.source_type.in_(
                [RewardSource.HABIT_COMPLETE.value, RewardSource.STREAK_DAY.value]
            ),
            or_(
                RewardEvent.source_id.in_(log_ids),
                RewardEvent.source_id.startswith(f"{template_id}:"),
            ),
        )
        .all()
    )
    for source_type, source_id in events:
        revoke(db, user, RewardSource(source_type), source_id)
    for log in logs:
        db.delete(log)
    db.delete(user_habit)


def remove_user_habit(db: Session, user: User, template_id: UUID) -> None:
    user_habit = (
        db.query(UserHabit)
        .filter(UserHabit.user_id == user.id, UserHabit.template_id == template_id)
        .with_for_update()
        .first()
    )
    if not user_habit:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Habit not found in your active routine")
    _purge_user_habit(db, user, user_habit)
    db.commit()


def _lock_owned_template(db: Session, user: User, template_id: UUID) -> HabitTemplate:
    template = (
        db.query(HabitTemplate)
        .filter(HabitTemplate.id == template_id)
        .with_for_update()
        .populate_existing()
        .first()
    )
    if not template or (not template.is_approved and template.creator_id != user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Habit template not found")
    if template.creator_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the creator can change this template")
    if template.is_approved:
        raise HTTPException(status.HTTP_409_CONFLICT, "Published templates can't be changed")
    return template


def _tracked_by_others(db: Session, user: User, template_id: UUID) -> bool:
    return (
        db.query(UserHabit.id)
        .filter(UserHabit.template_id == template_id, UserHabit.user_id != user.id)
        .first()
        is not None
    )


def update_template(db: Session, user: User, template_id: UUID, request: HabitTemplatePatchRequest):
    template = _lock_owned_template(db, user, template_id)
    if _tracked_by_others(db, user, template_id):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Other people use this template, so it can't be changed",
        )
    changes = request.model_dump(exclude_none=True)
    if "name" in changes:
        changes["name"] = changes["name"].strip()
        if not changes["name"]:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Name is required")
    if (
        "category_id" in changes
        and not db.query(Category.id).filter(Category.id == changes["category_id"]).first()
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Category not found")
    if "icon_id" in changes and not db.query(Icon.id).filter(Icon.id == changes["icon_id"]).first():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Icon not found")
    for field, value in changes.items():
        setattr(template, field, value)
    db.commit()
    return get_template_or_404(db, template_id, user.id)


def delete_template(db: Session, user: User, template_id: UUID) -> None:
    template = _lock_owned_template(db, user, template_id)
    used_by_others = (
        _tracked_by_others(db, user, template_id)
        or db.query(HabitLogging.id)
        .filter(HabitLogging.template_id == template_id, HabitLogging.user_id != user.id)
        .first()
        or db.query(Bookmark.id)
        .filter(
            Bookmark.target_type == BookmarkTarget.HABIT_TEMPLATE.value,
            Bookmark.target_id == template_id,
            Bookmark.user_id != user.id,
        )
        .first()
    )
    if used_by_others:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Other people use this template, so it can't be deleted",
        )
    user_habit = (
        db.query(UserHabit)
        .filter(UserHabit.user_id == user.id, UserHabit.template_id == template_id)
        .with_for_update()
        .first()
    )
    if user_habit:
        _purge_user_habit(db, user, user_habit)
    db.query(HabitLogging).filter(
        HabitLogging.template_id == template_id, HabitLogging.user_id == user.id
    ).delete(synchronize_session=False)
    db.query(Bookmark).filter(
        Bookmark.target_type == BookmarkTarget.HABIT_TEMPLATE.value,
        Bookmark.target_id == template_id,
    ).delete(synchronize_session=False)
    db.flush()
    db.delete(template)
    db.commit()
