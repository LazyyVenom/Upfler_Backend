from datetime import date, timedelta
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, aliased

from app.configs.config import settings
from app.core.observability import observability
from app.models.avatars import UserAvatar
from app.models.enums import PublishingType
from app.models.habits.habit_templates import HabitTemplate
from app.models.habits.user_habits import UserHabit
from app.models.moderation import Report, ReportStatus, ReportTargetType
from app.models.near import City, NearProfile
from app.models.users import User
from app.schemas.near import (
    CityOut,
    NearHabit,
    NearHabitCount,
    NearPeople,
    NearPerson,
    NearSection,
    NearSectionKind,
    NearSettings,
    NearSettingsUpdate,
)
from app.services.blocks import not_blocked_clause
from app.services.moderation import qualifying_reporter_clause
from app.services.social import display_name, viewer_relationship
from app.services.streaks import effective_streak
from app.services.visibility import active_user_clause
from app.utils.dates import local_today, utc_today

MINIMUM_AGE = 18
EARLIEST_BIRTH_YEAR = 1900
ACTIVE_DAYS = 30
CITY_LIMIT = 10
SECTION_LIMIT = 50
CANDIDATE_LIMIT = 1000


def adult_on(birth_date: date) -> date:
    try:
        return birth_date.replace(year=birth_date.year + MINIMUM_AGE)
    except ValueError:
        return date(birth_date.year + MINIMUM_AGE, 3, 1)


def _profile(db: Session, user_id: UUID) -> NearProfile | None:
    return db.query(NearProfile).filter(NearProfile.user_id == user_id).first()


def _city(db: Session, city_id: int) -> City:
    city = db.query(City).filter(City.id == city_id).first()
    if city is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "City not found")
    return city


def _to_settings(db: Session, profile: NearProfile | None) -> NearSettings:
    if profile is None:
        return NearSettings()
    city = _city(db, profile.city_id) if profile.city_id is not None else None
    return NearSettings(
        enabled=profile.enabled,
        adult_confirmed=profile.adult_confirmed_at is not None,
        eligible_on=profile.eligible_on,
        city=CityOut.model_validate(city) if city else None,
    )


def get_settings(db: Session, user: User) -> NearSettings:
    return _to_settings(db, _profile(db, user.id))


def is_city_change(db: Session, user: User, city_id: int) -> bool:
    _city(db, city_id)
    profile = _profile(db, user.id)
    return profile is not None and profile.city_id not in (None, city_id)


def _too_young() -> HTTPException:
    return HTTPException(status.HTTP_403_FORBIDDEN, "This is only for people 18 and over")


def _confirm_adult(db: Session, user: User, profile: NearProfile, birth_date: date | None) -> None:
    today = local_today(user.timezone)
    if profile.eligible_on and profile.eligible_on > today:
        raise _too_young()
    if birth_date is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Birth date is required")
    if birth_date.year < EARLIEST_BIRTH_YEAR or birth_date > today:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Enter a valid birth date")
    eligible_on = adult_on(birth_date)
    if eligible_on > today:
        profile.eligible_on = eligible_on
        db.commit()
        raise _too_young()
    profile.adult_confirmed_at = func.now()
    profile.eligible_on = None


def turn_on(db: Session, user: User, data: NearSettingsUpdate) -> NearSettings:
    _city(db, data.city_id)
    db.execute(
        insert(NearProfile)
        .values(user_id=user.id)
        .on_conflict_do_nothing(index_elements=["user_id"])
    )
    profile = db.query(NearProfile).filter(NearProfile.user_id == user.id).with_for_update().one()
    if profile.adult_confirmed_at is None:
        _confirm_adult(db, user, profile, data.birth_date)
    newly_on = not profile.enabled
    if newly_on:
        profile.enabled = True
        profile.enabled_at = func.now()
    profile.city_id = data.city_id
    db.commit()
    if newly_on:
        observability.capture("near_enabled", str(user.id), {})
    return _to_settings(db, profile)


def turn_off(db: Session, user: User) -> None:
    changed = (
        db.query(NearProfile)
        .filter(NearProfile.user_id == user.id, NearProfile.enabled.is_(True))
        .update({"enabled": False}, synchronize_session=False)
    )
    db.commit()
    if changed:
        observability.capture("near_disabled", str(user.id), {})


def search_cities(db: Session, user: User, query: str) -> list[City]:
    term = query.strip().lower()
    if not term:
        return []
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return (
        db.query(City)
        .filter(City.search_names.like(f"%|{escaped}%", escape="\\"))
        .order_by(
            (City.country_code == (user.country_code or "")).desc(),
            City.population.desc(),
            City.id,
        )
        .limit(CITY_LIMIT)
        .all()
    )


def _shareable_habit():
    return and_(UserHabit.publishing_type == PublishingType.PUBLIC, UserHabit.is_active.is_(True))


def _reported_users():
    reporter = aliased(User)
    return (
        select(Report.target_id)
        .join(reporter, reporter.id == Report.reporter_id)
        .where(
            Report.target_type == ReportTargetType.USER,
            Report.status == ReportStatus.OPEN,
            qualifying_reporter_clause(reporter),
        )
        .group_by(Report.target_id)
        .having(
            func.count(func.distinct(Report.reporter_id)) >= settings.AUTO_HIDE_REPORT_THRESHOLD
        )
    )


def _recently_active():
    since = utc_today() - timedelta(days=ACTIVE_DAYS)
    any_habit = UserHabit.__table__.alias("any_habit")
    return or_(
        NearProfile.enabled_at >= func.now() - timedelta(days=ACTIVE_DAYS),
        exists().where(any_habit.c.user_id == User.id, any_habit.c.last_logged_date >= since),
    )


def _listed(viewer: User):
    return and_(
        NearProfile.enabled.is_(True),
        NearProfile.adult_confirmed_at.isnot(None),
        User.id != viewer.id,
        User.username.isnot(None),
        active_user_clause(),
        not_blocked_clause(viewer.id, User.id),
        User.id.notin_(_reported_users()),
        _recently_active(),
        _shareable_habit(),
    )


def _my_habits(db: Session, user: User) -> list:
    return (
        db.query(HabitTemplate.id, HabitTemplate.name, HabitTemplate.category_id)
        .join(UserHabit, UserHabit.template_id == HabitTemplate.id)
        .filter(UserHabit.user_id == user.id, _shareable_habit())
        .order_by(HabitTemplate.name, HabitTemplate.id)
        .all()
    )


def _candidates(db: Session, viewer: User, *conditions) -> list:
    you_follow, follows_you = viewer_relationship(viewer.id)
    return (
        db.query(
            User.id.label("user_id"),
            User.username.label("username"),
            User.timezone.label("timezone"),
            display_name().label("name"),
            UserAvatar.svg_data.label("avatar_url"),
            HabitTemplate.id.label("template_id"),
            HabitTemplate.name.label("habit_name"),
            UserHabit.current_streak_count,
            UserHabit.last_completed_period,
            UserHabit.last_logged_date,
            UserHabit.target_type,
            you_follow,
            follows_you,
        )
        .select_from(NearProfile)
        .join(City, City.id == NearProfile.city_id)
        .join(User, User.id == NearProfile.user_id)
        .join(UserHabit, UserHabit.user_id == User.id)
        .join(HabitTemplate, HabitTemplate.id == UserHabit.template_id)
        .outerjoin(UserAvatar, UserAvatar.user_id == User.id)
        .filter(_listed(viewer), *conditions)
        .order_by(UserHabit.last_logged_date.desc().nullslast(), User.id, HabitTemplate.name)
        .limit(CANDIDATE_LIMIT)
        .all()
    )


def _to_people(rows, seen: set[UUID]) -> list[NearPerson]:
    people: dict[UUID, NearPerson] = {}
    for row in rows:
        if row.user_id in seen:
            continue
        today = local_today(row.timezone)
        person = people.setdefault(
            row.user_id,
            NearPerson(
                username=row.username,
                name=row.name,
                avatar_url=row.avatar_url,
                habits=[],
                you_follow=row.you_follow,
                follows_you=row.follows_you,
            ),
        )
        person.habits.append(NearHabit(id=row.template_id, name=row.habit_name))
        person.streak = max(
            person.streak,
            effective_streak(
                row.current_streak_count, row.last_completed_period, today, row.target_type
            ),
        )
        person.logged_today = person.logged_today or row.last_logged_date == today
    ranked = sorted(
        people.items(), key=lambda item: (-len(item[1].habits), -item[1].streak, item[1].username)
    )[:SECTION_LIMIT]
    seen.update(people)
    return [person for _, person in ranked]


def _active_city(db: Session, user: User) -> City | None:
    return (
        db.query(City)
        .join(NearProfile, NearProfile.city_id == City.id)
        .filter(
            NearProfile.user_id == user.id,
            NearProfile.enabled.is_(True),
            NearProfile.adult_confirmed_at.isnot(None),
        )
        .first()
    )


def list_people(db: Session, user: User, habit_id: UUID | None) -> NearPeople:
    city = _active_city(db, user)
    if city is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Turn on Near you first")
    mine = _my_habits(db, user)
    chosen = [habit for habit in mine if habit_id is None or habit.id == habit_id]
    template_ids = [habit.id for habit in chosen]
    category_ids = {habit.category_id for habit in chosen}
    in_city = NearProfile.city_id == city.id
    same_habit = UserHabit.template_id.in_(template_ids)
    searches = (
        (NearSectionKind.SAME_CITY, (in_city, same_habit)),
        (
            NearSectionKind.SIMILAR_CITY,
            (in_city, ~same_habit, HabitTemplate.category_id.in_(category_ids)),
        ),
        (
            NearSectionKind.SAME_COUNTRY,
            (~in_city, City.country_code == city.country_code, same_habit),
        ),
    )
    seen: set[UUID] = set()
    sections = []
    for kind, conditions in searches if chosen else ():
        people = _to_people(_candidates(db, user, *conditions), seen)
        if people:
            sections.append(NearSection(kind=kind, people=people))
    return NearPeople(
        city=CityOut.model_validate(city),
        habits=[NearHabit(id=habit.id, name=habit.name) for habit in mine],
        sections=sections,
    )


def count_for_habit(db: Session, user: User, template_id: UUID) -> NearHabitCount:
    city = _active_city(db, user)
    if city is None:
        return NearHabitCount(enabled=False)
    count = (
        db.query(func.count(func.distinct(User.id)))
        .select_from(NearProfile)
        .join(User, User.id == NearProfile.user_id)
        .join(UserHabit, UserHabit.user_id == User.id)
        .filter(
            _listed(user),
            NearProfile.city_id == city.id,
            UserHabit.template_id == template_id,
        )
        .scalar()
    )
    return NearHabitCount(enabled=True, count=count)
