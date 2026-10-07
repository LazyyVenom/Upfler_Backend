from datetime import date, timedelta
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import and_, case, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Query, Session
from sqlalchemy.orm.query import RowReturningQuery

from app.models.categories import Category
from app.models.habits.habit_loggings import HabitLogging, Status
from app.models.habits.habit_templates import HabitTemplate
from app.models.habits.user_habits import UserHabit
from app.models.icons import Icon
from app.models.rewards import RewardSource
from app.models.units import Unit
from app.models.users import User
from app.schemas.common_enums import PublishingType, TargetType
from app.schemas.habits import (
    HabitLogPostRequest,
    HabitTemplatePostRequest,
    LogMode,
    TakeHabitRequest,
)
from app.schemas.rewards import RewardSummary
from app.services.rewards import award, revoke
from app.services.streaks import recompute_streak
from app.utils.dates import local_today

MAX_BACKFILL_DAYS = 30
REWARD_WINDOW_DAYS = 1


def get_user_habit_progress(db: Session, user: User) -> RowReturningQuery:
    today = local_today(user.timezone)
    week_ago = today - timedelta(days=6)
    month_ago = today - timedelta(days=29)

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
                        HabitLogging.date >= week_ago,
                    ),
                    HabitLogging.value,
                ),
                (
                    UserHabit.target_type == TargetType.MONTHLY,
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
                HabitLogging.date >= month_ago,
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


def build_template_query(db: Session) -> RowReturningQuery:
    return (
        db.query(
            HabitTemplate.id,
            Category.name.label("category_name"),
            HabitTemplate.name,
            Icon.url.label("icon_url"),
            HabitTemplate.habit_type,
            Unit.name.label("unit_name"),
            Unit.abbreviation.label("unit_abbreviation"),
        )
        .join(Category, HabitTemplate.category_id == Category.id)
        .outerjoin(Icon, HabitTemplate.icon_id == Icon.id)
        .join(Unit, HabitTemplate.unit_id == Unit.id)
    )


def get_user_habit_templates(db: Session, user_id: UUID) -> RowReturningQuery:
    return build_template_query(db).filter(HabitTemplate.creator_id == user_id)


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
    user_habit = get_user_habit(db, user_id, template_id)

    if mine:
        return user_habit

    if user_habit.publishing_type == PublishingType.PRIVATE:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This habit is private")

    if user_habit.publishing_type == PublishingType.FRIENDS and not is_friend:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This habit is friends-only")

    return user_habit


def get_user_habit_loggings(
    db: Session,
    user_id: UUID,
    template_id: UUID,
    start_date: date,
    end_date: date,
    mine: bool = False,
    is_friend: bool = False,
) -> Query[HabitLogging]:
    check_habit_access(db, user_id, template_id, mine=mine, is_friend=is_friend)

    return db.query(HabitLogging).filter(
        HabitLogging.user_id == user_id,
        HabitLogging.template_id == template_id,
        HabitLogging.date >= start_date,
        HabitLogging.date <= end_date,
    )


def resolve_status(value: float, target_value: float) -> Status:
    if target_value and value >= target_value:
        return Status.COMPLETE
    return Status.INCOMPLETE


def _apply_log(
    db: Session, user: User, request: HabitLogPostRequest
) -> tuple[HabitLogging, RewardSummary | None]:
    user_habit = get_user_habit(db, user.id, request.template_id)
    db.refresh(user_habit, with_for_update=True)
    statement = insert(HabitLogging).values(
        user_id=user.id,
        template_id=request.template_id,
        value=max(request.value, 0),
        date=request.date,
        log_note=request.log_note,
        status=resolve_status(max(request.value, 0), user_habit.target_value),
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
    log = db.query(HabitLogging).filter(HabitLogging.id == log_id).with_for_update().one()
    log.status = resolve_status(log.value, user_habit.target_value)
    today = local_today(user.timezone)
    recompute_streak(db, user_habit, today)
    streak_source_id = f"{log.template_id}:{log.date.isoformat()}"
    rewards = None
    if log.status == Status.COMPLETE:
        if log.date >= today - timedelta(days=REWARD_WINDOW_DAYS):
            rewards = award(db, user, RewardSource.HABIT_COMPLETE, str(log.id))
        if user_habit.current_streak_count >= 2 and log.date == today:
            award(db, user, RewardSource.STREAK_DAY, streak_source_id)
    else:
        revoke(db, user, RewardSource.HABIT_COMPLETE, str(log.id))
        revoke(db, user, RewardSource.STREAK_DAY, streak_source_id)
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
    log, rewards = _apply_log(db, user, request)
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
    log = (
        db.query(HabitLogging)
        .filter(HabitLogging.id == log_id, HabitLogging.user_id == user.id)
        .first()
    )
    if not log:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Log not found")
    user_habit = get_user_habit(db, user.id, log.template_id)
    db.refresh(user_habit, with_for_update=True)
    revoke(db, user, RewardSource.HABIT_COMPLETE, str(log.id))
    revoke(db, user, RewardSource.STREAK_DAY, f"{log.template_id}:{log.date.isoformat()}")
    db.delete(log)
    db.flush()
    recompute_streak(db, user_habit, local_today(user.timezone))
    db.commit()


def search_templates(
    db: Session, category_id: UUID | None = None, search_query: str | None = None
) -> RowReturningQuery:
    query = build_template_query(db)

    if category_id:
        query = query.filter(HabitTemplate.category_id == category_id)

    if search_query:
        escaped = (
            search_query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        )
        query = query.filter(HabitTemplate.name.ilike(f"{escaped}%", escape="\\"))

    return query.order_by(HabitTemplate.name)


def get_template_or_404(db: Session, template_id: UUID):
    template = build_template_query(db).filter(HabitTemplate.id == template_id).first()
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


def take_template(db: Session, user_id: UUID, request: TakeHabitRequest) -> str:
    if not db.query(HabitTemplate.id).filter(HabitTemplate.id == request.template_id).first():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Habit template not found")

    statement = (
        insert(UserHabit)
        .values(
            user_id=user_id,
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
        .returning(UserHabit.id)
    )
    db.execute(statement)
    db.commit()
    return "ok"


def remove_user_habit(db: Session, user: User, template_id: UUID) -> None:
    user_habit = (
        db.query(UserHabit)
        .filter(UserHabit.user_id == user.id, UserHabit.template_id == template_id)
        .with_for_update()
        .first()
    )
    if not user_habit:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "Habit not found in your active routine"
        )

    logs = (
        db.query(HabitLogging)
        .filter(
            HabitLogging.user_id == user.id,
            HabitLogging.template_id == template_id,
        )
        .with_for_update()
        .all()
    )
    for log in logs:
        revoke(db, user, RewardSource.HABIT_COMPLETE, str(log.id))
        revoke(db, user, RewardSource.STREAK_DAY, f"{log.template_id}:{log.date.isoformat()}")
        db.delete(log)

    db.delete(user_habit)
    db.commit()
