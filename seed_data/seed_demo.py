import os
import random
import secrets
import uuid
from datetime import datetime, timedelta
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.configs.logger_config import logger
from app.core.security import hash_password
from app.db.database import SessionLocal
from app.db.seed import seed_default_icon, seed_habit_units
from app.models.bookmarks import BookmarkTarget
from app.models.categories import Category
from app.models.enums import PublishingType, TargetType
from app.models.focus import FocusKind, FocusMode, FocusSession
from app.models.goals import Goal
from app.models.habits.habit_loggings import HabitLogging
from app.models.habits.habit_templates import HabitTemplate, HabitType
from app.models.habits.user_habits import UserHabit
from app.models.learnings import Learning
from app.models.pets import UserPet
from app.models.posts import AttachmentType, Post, PostReaction, ReactionType
from app.models.social_profiles import SocialProfile
from app.models.tasks import Task
from app.models.trackers import ProgressTracker
from app.models.treasure import ChestOpening, ChestTier, CollectibleCard, UserChest
from app.models.units import Unit
from app.models.user_interests import UserInterest
from app.models.users import AccountStatus, User
from app.schemas.account import SocialProfileItem
from app.schemas.focus import FocusSessionCreate
from app.schemas.habits import HabitLogPostRequest, HabitTemplatePostRequest, TakeHabitRequest
from app.schemas.learnings import LearningCreate
from app.schemas.pets import AdoptRequest
from app.schemas.social.posts import PostAttachmentCreate, PostCreate
from app.schemas.tasks import TaskCreationRequest, TaskUpdateRequest
from app.schemas.trackers import TrackerCreate, UnitCreate
from app.services import bookmarks, pets, social, trackers, treasure
from app.services.account import replace_social_profiles
from app.services.categories import add_user_interest
from app.services.focus import create_session
from app.services.habits import (
    MAX_BACKFILL_DAYS,
    create_template,
    get_user_habit,
    log_habit,
    resolve_status,
    take_template,
)
from app.services.learnings import create_learning
from app.services.posts import create_post, toggle_reaction
from app.services.streaks import recompute_streak
from app.services.tasks import create_task, update_task
from app.utils.dates import local_today, resolve_zone
from seed_data.habit_units import HABIT_UNITS

DEMO_USERNAME = "demo"
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD") or secrets.token_urlsafe(12)
DEMO_EMAIL = "demo@upfler.dev"
NAMESPACE = uuid.UUID("5d0c3f1e-8a54-4c55-9a52-3f0f6a9d2b11")

TEMPLATES = [
    ("Morning Run", "Health & Fitness", "Kilometers"),
    ("Gym Strength Workout", "Health & Fitness", "Minutes"),
    ("Daily Hydration Goal", "Health & Fitness", "Liters"),
    ("Deep Code Practice", "Learning & Education", "Minutes"),
    ("Read Non-Fiction Books", "Learning & Education", "Pages"),
    ("Language Practice", "Learning & Education", "Minutes"),
    ("Deep Work Focus Blocks", "Productivity", "Hours"),
    ("Daily Task Planning", "Productivity", "Sessions"),
    ("Morning Meditation", "Mindfulness & Wellbeing", "Minutes"),
    ("Gratitude Journaling", "Mindfulness & Wellbeing", "Words"),
    ("Weekly Budget Review", "Finance & Budgeting", "Sessions"),
    ("Creative Writing Practice", "Creativity & Arts", "Words"),
    ("Music Instrument Practice", "Creativity & Arts", "Minutes"),
    ("Network With Peers", "Career & Professional", "Times"),
    ("Cook a Fresh Healthy Meal", "Home & Organization", "Times"),
]

DEMO_HABITS = [
    ("Morning Run", 5.0, TargetType.DAILY, PublishingType.PUBLIC, 0, 12, 2, 17),
    ("Deep Code Practice", 60.0, TargetType.DAILY, PublishingType.PUBLIC, 1, 8, 1, 21),
    ("Read Non-Fiction Books", 20.0, TargetType.DAILY, PublishingType.FRIENDS, 0, 5, 3, 10),
    ("Morning Meditation", 15.0, TargetType.DAILY, PublishingType.PRIVATE, 0, 21, 1, 14),
    ("Deep Work Focus Blocks", 10.0, TargetType.WEEKLY, PublishingType.PUBLIC, 0, 0, 0, 0),
    ("Weekly Budget Review", 1.0, TargetType.WEEKLY, PublishingType.PRIVATE, 0, 0, 0, 0),
]

WEEKLY_PLANS = {
    "Deep Work Focus Blocks": [4.0, 11.0, 12.5, 10.0, 13.0, 6.0, 11.0, 10.0],
    "Weekly Budget Review": [1, 1, 1, 0, 1, 1, 1, 1],
}

PEOPLE = [
    (
        "maya_runs",
        "Maya",
        "Iyer",
        "Asia/Kolkata",
        "IN",
        "Marathon-in-progress. Early mornings and long runs.",
        "rose",
        "dark",
    ),
    (
        "liam_codes",
        "Liam",
        "O'Connor",
        "Europe/Dublin",
        "IE",
        "Backend dev. Shipping small things every single day.",
        "indigo",
        "system",
    ),
    (
        "sofia_reads",
        "Sofia",
        "Rossi",
        "Europe/Rome",
        "IT",
        "50 books a year, one page at a time.",
        "amber",
        "light",
    ),
    (
        "kenji_zen",
        "Kenji",
        "Tanaka",
        "Asia/Tokyo",
        "JP",
        "Meditation, tea and quiet mornings.",
        "emerald",
        "dark",
    ),
    (
        "amara_builds",
        "Amara",
        "Okafor",
        "Africa/Lagos",
        "NG",
        "Building a startup and a routine that survives it.",
        "violet",
        "dark",
    ),
    (
        "noah_lifts",
        "Noah",
        "Williams",
        "America/New_York",
        "US",
        "Lifting heavy, sleeping well, repeating.",
        "blue",
        "light",
    ),
    (
        "priya_draws",
        "Priya",
        "Nair",
        "Asia/Kolkata",
        "IN",
        "Sketching daily. Illustrator in the making.",
        "cyan",
        "system",
    ),
    (
        "lucas_moves",
        "Lucas",
        "Silva",
        "America/Sao_Paulo",
        "BR",
        "Capoeira, cycling, and consistent journaling.",
        "zinc",
        "dark",
    ),
    (
        "emma_writes",
        "Emma",
        "Larsen",
        "Europe/Copenhagen",
        "DK",
        "Writing 500 words before breakfast.",
        "amber",
        "light",
    ),
    (
        "omar_learns",
        "Omar",
        "Haddad",
        "Asia/Dubai",
        "AE",
        "Learning Spanish and personal finance in parallel.",
        "emerald",
        "system",
    ),
]

PERSON_HABITS = [
    ["Morning Run", "Daily Hydration Goal"],
    ["Deep Code Practice", "Daily Task Planning"],
    ["Read Non-Fiction Books", "Gratitude Journaling"],
    ["Morning Meditation", "Cook a Fresh Healthy Meal"],
    ["Deep Work Focus Blocks", "Network With Peers"],
    ["Gym Strength Workout", "Daily Hydration Goal"],
    ["Music Instrument Practice", "Creative Writing Practice"],
    ["Language Practice", "Gratitude Journaling"],
    ["Creative Writing Practice", "Read Non-Fiction Books"],
    ["Language Practice", "Weekly Budget Review"],
]

PERSON_DAYS = [38, 30, 26, 34, 20, 16, 12, 8, 22, 5]

LEARNINGS = [
    (
        "Spaced repetition beats cramming",
        "Reviewing a concept at growing intervals keeps it in memory with far less total effort.",
        "Learning & Education",
    ),
    (
        "Zone 2 builds the base",
        "Most weekly running should feel conversational; speed work only works on top of an aerobic base.",
        "Health & Fitness",
    ),
    (
        "Write the test first",
        "A failing test clarifies what done means before any code exists.",
        "Productivity",
    ),
    (
        "Pay yourself first",
        "Automating a transfer on payday removes the willpower step from saving.",
        "Finance & Budgeting",
    ),
    (
        "Breath is the anchor",
        "When attention drifts in meditation, noticing the drift is the rep, not avoiding it.",
        "Mindfulness & Wellbeing",
    ),
    (
        "Constraints spark creativity",
        "A tight limit on time or palette forces decisions and makes finishing easier.",
        "Creativity & Arts",
    ),
    (
        "Ask for the problem, not the solution",
        "Interviewing peers about their pain points surfaces better ideas than pitching mine.",
        "Career & Professional",
    ),
]

DEMO_TASKS = [
    ("Draft Q4 roadmap", 2, 48, False, PublishingType.PUBLIC),
    ("Book dentist appointment", 1, 120, False, PublishingType.PRIVATE),
    ("Renew gym membership", 0, 20, False, PublishingType.PRIVATE),
    ("Read the Postgres internals chapter", 3, None, False, PublishingType.FRIENDS),
    ("Submit expense report", 9, -72, False, PublishingType.PRIVATE),
    ("Reply to landlord email", 4, -20, False, PublishingType.PRIVATE),
    ("File tax documents", 13, -140, False, PublishingType.PRIVATE),
    ("Review pull requests", 12, -250, True, PublishingType.PUBLIC),
    ("Plan weekly meals", 11, -230, True, PublishingType.PRIVATE),
    ("Call parents", 10, -200, True, PublishingType.PRIVATE),
    ("Set up CI pipeline", 8, -150, True, PublishingType.PUBLIC),
    ("Clean the workspace", 6, -100, True, PublishingType.PRIVATE),
    ("Write release notes", 5, -80, True, PublishingType.FRIENDS),
    ("Prepare demo slides", 3, -40, True, PublishingType.PUBLIC),
    ("Buy groceries", 1, -10, True, PublishingType.PRIVATE),
]


def _has(db: Session, model, user_id) -> bool:
    return db.query(model).filter(model.user_id == user_id).first() is not None


def _ensure_units(db: Session) -> dict[str, Unit]:
    seed_habit_units(db)
    return {name: db.query(Unit).filter(Unit.name == name).first() for name in HABIT_UNITS}


def _ensure_user(
    db: Session,
    username: str,
    email: str,
    first: str,
    last: str,
    bio: str,
    tz: str,
    country: str,
    accent: str,
    theme: str,
) -> tuple[User, bool]:
    user = db.query(User).filter(User.username == username).first()
    if user:
        return user, False
    user = User(
        username=username,
        email=email,
        first_name=first,
        last_name=last,
        bio=bio,
        timezone=tz,
        country_code=country,
        accent_color=accent,
        theme=theme,
        password_hash=hash_password(DEMO_PASSWORD),
        email_verified=True,
        account_status=AccountStatus.ACTIVE,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user, True


def _ensure_templates(
    db: Session, creator: User, units: dict[str, Unit]
) -> dict[str, HabitTemplate]:
    icon = seed_default_icon(db)
    categories = {row.name: row.id for row in db.query(Category).all()}
    result = {}
    for name, category, unit in TEMPLATES:
        template = db.query(HabitTemplate).filter(HabitTemplate.name == name).first()
        if not template:
            template = create_template(
                db,
                creator.id,
                HabitTemplatePostRequest(
                    category_id=categories[category],
                    name=name,
                    icon_id=icon.id,
                    habit_type=HabitType.POSITIVE,
                    unit_id=units[unit].id,
                ),
            )
        if not template.is_approved:
            template.is_approved = True
            db.commit()
        result[name] = template
    return result


def _amount(unit: str, value: float) -> float:
    return round(value, 1) if unit in ("Kilometers", "Liters", "Hours") else float(round(value))


def _daily_pattern(rng: random.Random, length: int, start: int, cur: int, gap: int, past: int):
    pattern = ["G"] * length
    for index in range(length):
        if index < start:
            continue
        if index < start + cur:
            pattern[index] = "C"
        elif index < start + cur + gap:
            pattern[index] = "P" if index == start + cur and gap > 1 else "G"
        elif index < start + cur + gap + past:
            pattern[index] = "C"
        else:
            pattern[index] = rng.choices("CPG", weights=[6, 2, 2])[0]
    return pattern


def _habit_unit_name(template: HabitTemplate, units: dict[str, Unit]) -> str:
    return next(name for name, unit in units.items() if unit.id == template.unit_id)


def _log(db: Session, user: User, template: HabitTemplate, day, value: float, note=None):
    if day < local_today(user.timezone) - timedelta(days=MAX_BACKFILL_DAYS):
        user_habit = get_user_habit(db, user.id, template.id)
        db.add(
            HabitLogging(
                user_id=user.id,
                template_id=template.id,
                date=day,
                value=value,
                log_note=note,
                status=resolve_status(value, user_habit.target_value),
            )
        )
        db.commit()
        return
    log_habit(
        db,
        user,
        HabitLogPostRequest(template_id=template.id, value=value, date=day, log_note=note),
    )


def _seed_daily_logs(db, user, template, unit, target, spec, rng, days, today):
    start, cur, gap, past = spec
    notes = ["Felt strong", "Quick one before work", "Late but done", None, None, None]
    for offset, mark in enumerate(_daily_pattern(rng, days, start, cur, gap, past)):
        if mark == "G":
            continue
        factor = rng.uniform(1.0, 1.25) if mark == "C" else rng.uniform(0.3, 0.8)
        _log(
            db,
            user,
            template,
            today - timedelta(days=offset),
            _amount(unit, target * factor),
            rng.choice(notes),
        )


def _seed_weekly_logs(db, user, template, unit, plan, rng, days, today):
    week_start = today - timedelta(days=today.weekday())
    for week, total in enumerate(plan):
        if not total:
            continue
        first = week_start - timedelta(weeks=week)
        available = [
            first + timedelta(days=i)
            for i in range(7)
            if today - timedelta(days=days - 1) <= first + timedelta(days=i) <= today
        ]
        if not available:
            continue
        chosen = sorted(rng.sample(available, min(len(available), 1 if total <= 1 else 3)))
        for day in chosen:
            _log(db, user, template, day, _amount(unit, total / len(chosen)))


def _take_and_log_habits(db, user, templates, units, specs, rng, days):
    today = local_today(user.timezone)
    for name, target, target_type, publishing, start, cur, gap, past in specs:
        template = templates[name]
        take_template(
            db,
            user,
            TakeHabitRequest(
                template_id=template.id,
                target_value=target,
                target_type=target_type,
                publishing_type=publishing,
            ),
        )
        unit = _habit_unit_name(template, units)
        if target_type == TargetType.WEEKLY:
            plan = WEEKLY_PLANS.get(name, [target] * 5)
            _seed_weekly_logs(db, user, template, unit, plan, rng, days, today)
        else:
            _seed_daily_logs(
                db, user, template, unit, target, (start, cur, gap, past), rng, days, today
            )
        recompute_streak(db, get_user_habit(db, user.id, template.id), today)
        db.commit()


def _person_specs(index: int, rng: random.Random, templates, units):
    specs = []
    for name in PERSON_HABITS[index]:
        unit = _habit_unit_name(templates[name], units)
        target = {"Kilometers": 3.0, "Liters": 2.0, "Hours": 6.0, "Sessions": 1.0}.get(unit)
        weekly = unit in ("Hours", "Sessions") and name in WEEKLY_PLANS
        specs.append(
            (
                name,
                target or {"Minutes": 30.0, "Pages": 15.0, "Words": 300.0, "Times": 1.0}[unit],
                TargetType.WEEKLY if weekly else TargetType.DAILY,
                rng.choice([PublishingType.PUBLIC, PublishingType.FRIENDS]),
                0,
                rng.randint(2, 9),
                rng.randint(1, 3),
                rng.randint(3, 10),
            )
        )
    return specs


def _seed_tasks(db: Session, user: User, specs, now: datetime):
    zone = resolve_zone(user.timezone)
    for title, created_days, due_hours, complete, publishing in specs:
        end_time = now + timedelta(hours=due_hours) if due_hours is not None else None
        task, _ = create_task(
            db,
            user,
            TaskCreationRequest(title=title, end_time=end_time, publishing_type=publishing),
        )
        created = (now - timedelta(days=created_days)).astimezone(zone)
        task.created_at = created
        if complete:
            task, _ = update_task(db, user, task.id, TaskUpdateRequest(completed=True))
            task.completed_at = created + timedelta(hours=rng_hours(task.id))
        db.commit()


def rng_hours(seed) -> int:
    return random.Random(str(seed)).randint(2, 30)


def _seed_goals(db: Session, user: User, items):
    for title, description, quote, publishing in items:
        db.add(
            Goal(
                user_id=user.id,
                title=title,
                description=description,
                quote=quote,
                publishing_type=publishing,
            )
        )
    db.commit()


def _seed_learnings(db: Session, user: User, items):
    for title, takeaway, category in items:
        create_learning(db, user, LearningCreate(title=title, takeaway=takeaway, category=category))


def _seed_trackers(db: Session, user: User, rng: random.Random):
    trackers.create_unit(
        db, user, UnitCreate(label="Pomodoros", value="pomos", position="suffix", category="custom")
    )
    specs = [
        (
            "Half-marathon training",
            150.0,
            "km",
            "suffix",
            0.5,
            "emerald",
            [4, 5, 8, 6, 10, 5, 12, 6, 14],
        ),
        ("Books finished", 24.0, "books", "suffix", 1, "amber", [1, 1, 1, 1, 1, 1, 1, 1, 1]),
        (
            "Emergency fund",
            50000.0,
            "₹",
            "prefix",
            500,
            "indigo",
            [3000, 2000, 5000, 2500, 4000, 3500],
        ),
    ]
    for title, target, label, position, step, color, entries in specs:
        tracker = trackers.create_tracker(
            db,
            user,
            TrackerCreate(
                title=title,
                target_value=target,
                unit_label=label,
                unit_position=position,
                step=step,
                color_theme=color,
            ),
        )
        for amount in entries:
            trackers.add_entry(
                db, user, tracker.id, float(amount), rng.choice([None, "Logged", "Nice progress"])
            )


def _add_session(db: Session, user: User, direct: bool, fields: dict):
    if not direct:
        create_session(db, user, FocusSessionCreate(**fields))
        return
    request = SimpleNamespace(**{"template_id": None, **fields})
    exists = (
        db.query(FocusSession.id)
        .filter(
            FocusSession.user_id == user.id,
            FocusSession.client_session_id == request.client_session_id,
        )
        .first()
    )
    if exists:
        return
    db.add(
        FocusSession(
            user_id=user.id,
            template_id=request.template_id,
            kind=request.kind.value,
            mode=request.mode.value,
            planned_seconds=request.planned_seconds,
            duration_seconds=request.duration_seconds,
            started_at=request.started_at,
            ended_at=request.ended_at,
            completed=request.completed,
            client_session_id=request.client_session_id,
        )
    )
    db.commit()


def _drop_overlaps(groups: list) -> list:
    kept = []
    free_at = None
    for group in sorted(groups, key=lambda item: item[1]["started_at"]):
        _, session, brk = group
        if free_at is not None and session["started_at"] < free_at:
            continue
        kept.append(group)
        free_at = (brk or session)["ended_at"]
    return kept


def _focus_schedule(username: str, templates, zone, today, now, rng: random.Random) -> list:
    linked = [
        templates["Deep Code Practice"],
        templates["Morning Meditation"],
        templates["Deep Work Focus Blocks"],
    ]
    groups = []
    for back in range(0, 14):
        day = today - timedelta(days=back)
        slots = [(7, 30), (19, 0)] if back % 2 == 0 else [(20, 15)]
        for slot_index, (hour, minute) in enumerate(slots):
            kind = FocusKind.TIMER if (back + slot_index) % 3 else FocusKind.STOPWATCH
            planned = 25 * 60 if kind == FocusKind.TIMER else None
            seconds = planned if planned and rng.random() < 0.7 else rng.randint(20, 70) * 60
            if back == 0:
                end = now - timedelta(hours=1 + 4 * slot_index)
                start = end - timedelta(seconds=seconds)
            else:
                start = datetime(day.year, day.month, day.day, hour, minute, tzinfo=zone)
                end = start + timedelta(seconds=seconds)
            template = linked[(back + slot_index) % len(linked)]
            session = dict(
                kind=kind,
                mode=FocusMode.FOCUS,
                template_id=template.id,
                planned_seconds=planned,
                duration_seconds=seconds,
                started_at=start,
                ended_at=end,
                completed=True,
                log_to_habit=back == 0,
                client_session_id=uuid.uuid5(NAMESPACE, f"{username}:focus:{back}:{slot_index}"),
            )
            brk = None
            if kind == FocusKind.TIMER and back > 0:
                brk = dict(
                    kind=FocusKind.TIMER,
                    mode=FocusMode.SHORT_BREAK,
                    planned_seconds=300,
                    duration_seconds=300,
                    started_at=end,
                    ended_at=end + timedelta(minutes=5),
                    completed=True,
                    log_to_habit=False,
                    client_session_id=uuid.uuid5(
                        NAMESPACE, f"{username}:break:{back}:{slot_index}"
                    ),
                )
            groups.append((back >= 2, session, brk))
    return _drop_overlaps(groups)


def _seed_focus(db: Session, user: User, templates, rng: random.Random):
    zone = resolve_zone(user.timezone)
    schedule = _focus_schedule(
        user.username,
        templates,
        zone,
        local_today(user.timezone),
        datetime.now(zone),
        rng,
    )
    for direct, session, brk in schedule:
        _add_session(db, user, direct, session)
        if brk is not None:
            _add_session(db, user, direct, brk)
    return len(schedule)


def _assets(db: Session, user: User) -> dict:
    return {
        "log": db.query(HabitLogging)
        .filter(HabitLogging.user_id == user.id)
        .order_by(HabitLogging.date.desc())
        .first(),
        "learning": db.query(Learning).filter(Learning.user_id == user.id).first(),
        "goal": db.query(Goal).filter(Goal.user_id == user.id).first(),
        "task": db.query(Task).filter(Task.user_id == user.id, Task.completed.is_(True)).first(),
    }


def _snapshot(kind: AttachmentType, asset) -> PostAttachmentCreate | None:
    if asset is None:
        return None
    field = {
        AttachmentType.HABIT_LOG: "habit_log_id",
        AttachmentType.LEARNING: "learning_id",
        AttachmentType.GOAL: "goal_id",
        AttachmentType.TASK: "task_id",
    }[kind]
    return PostAttachmentCreate(attachment_type=kind, **{field: asset.id})


def _seed_posts(db: Session, user: User, plans):
    assets = _assets(db, user)
    created = []
    for title, content, publishing, kind in plans:
        attachment = _snapshot(kind, assets[kind.name.lower().replace("habit_log", "log")])
        post = create_post(
            db,
            user,
            PostCreate(
                title=title,
                content=content,
                publishing_type=publishing,
                attachments=[attachment] if attachment else [],
            ),
        )
        created.append(post)
    return created


def _seed_interests_and_profiles(db: Session, user: User, interests, profiles):
    existing = {
        row.category_id for row in db.query(UserInterest).filter(UserInterest.user_id == user.id)
    }
    categories = {row.name: row.id for row in db.query(Category).all()}
    for name in interests:
        if name in categories and categories[name] not in existing:
            add_user_interest(db, user.id, categories[name])
    if not _has(db, SocialProfile, user.id):
        replace_social_profiles(
            db, user, [SocialProfileItem(platform=p, url=u) for p, u in profiles]
        )


def _seed_treasure(db: Session, user: User):
    treasure.get_progress(db, user)
    db.commit()
    if db.query(ChestOpening).filter(ChestOpening.user_id == user.id).first():
        return
    rng = random.Random(2024)
    pet_cards = {
        row.id for row in db.query(CollectibleCard).filter(CollectibleCard.category == "PET")
    }
    skin_cards = {
        row.id for row in db.query(CollectibleCard).filter(CollectibleCard.category == "SKIN")
    }
    for attempt in range(40):
        owned = set(treasure.get_progress(db, user).unlocked_card_ids)
        if attempt >= 3 and owned & pet_cards and owned & skin_cards:
            break
        tier = next(
            (
                t
                for t in (ChestTier.GOLD, ChestTier.IRON, ChestTier.WOODEN)
                if db.query(UserChest)
                .filter(
                    UserChest.user_id == user.id, UserChest.tier == t.value, UserChest.count > 0
                )
                .first()
            ),
            None,
        )
        if tier is None:
            treasure.grant_chest(db, user.id, ChestTier.WOODEN.value, 1)
            tier = ChestTier.WOODEN
        treasure.open_chest(db, user, tier, rng)
        db.commit()


def _seed_pets(db: Session, user: User):
    pets.ensure_starter_pet(db, user)
    db.commit()
    owned = {row.species_id for row in db.query(UserPet).filter(UserPet.user_id == user.id)}
    if len(owned) < 2:
        progress = treasure.get_progress(db, user)
        unlocked = set(progress.unlocked_card_ids)
        target = next(
            (
                s
                for s in pets.list_species(db, user)
                if s.id not in owned and s.unlock_card_id in unlocked
            ),
            None,
        )
        try:
            if target:
                pets.adopt(db, user, AdoptRequest(species_id=target.id, method="CARDS"))
            else:
                pets.adopt(
                    db, user, AdoptRequest(species_id="kitty", nickname="Byte", method="TREATS")
                )
            db.commit()
        except HTTPException:
            db.rollback()
    primary = (
        db.query(UserPet).filter(UserPet.user_id == user.id, UserPet.is_primary.is_(True)).first()
    )
    if primary:
        for action in (pets.feed, pets.interact):
            try:
                action(db, user, primary.id)
                db.commit()
            except HTTPException:
                db.rollback()
        try:
            pets.daily_visit(db, user)
            db.commit()
        except HTTPException:
            db.rollback()


def _seed_social_graph(db: Session, demo: User, others: list[User]):
    for other in others[:6]:
        social.follow_user(db, demo, other.username)
    for other in others[:8]:
        social.follow_user(db, other, demo.username)
    for index, other in enumerate(others):
        for step in (1, 2):
            target = others[(index + step) % len(others)]
            if target.id != other.id:
                social.follow_user(db, other, target.username)


def _seed_reactions_and_bookmarks(
    db: Session, demo: User, others: list[User], demo_posts, other_posts
):
    if db.query(PostReaction).filter(PostReaction.user_id.in_([u.id for u in others])).first():
        return
    kinds = list(ReactionType)
    planned = [
        (post, other, kinds[(index + len(post.title or "")) % len(kinds)])
        for post in demo_posts[:3]
        for index, other in enumerate(others[:7])
    ]
    for index, post in enumerate(other_posts):
        planned.append((post, demo, kinds[index % len(kinds)]))
        planned.extend(
            (post, other, kinds[(index + 1) % len(kinds)])
            for other in others[index % 3 : index % 3 + 3]
            if other.id != post.user_id
        )
    for post, reactor, kind in planned:
        try:
            toggle_reaction(db, post.id, reactor, kind)
        except HTTPException:
            db.rollback()
    for post in other_posts[:4]:
        if post.publishing_type == PublishingType.PUBLIC:
            bookmarks.add_bookmark(db, demo, BookmarkTarget.POST, post.id)


def run_demo(db: Session) -> dict:
    rng = random.Random(42)
    now = datetime.now(resolve_zone("UTC"))
    units = _ensure_units(db)

    demo, demo_created = _ensure_user(
        db,
        DEMO_USERNAME,
        DEMO_EMAIL,
        "Demo",
        "User",
        "Building better habits, one day at a time. Runner, reader, and part-time builder.",
        "Asia/Kolkata",
        "IN",
        "indigo",
        "dark",
    )
    others = []
    for person in PEOPLE:
        username, first, last, tz, country, bio, accent, theme = person
        user, _ = _ensure_user(
            db, username, f"{username}@upfler.dev", first, last, bio, tz, country, accent, theme
        )
        others.append(user)

    templates = _ensure_templates(db, demo, units)

    for index, user in enumerate(others):
        if not _has(db, UserHabit, user.id):
            specs = _person_specs(index, rng, templates, units)
            _take_and_log_habits(db, user, templates, units, specs, rng, PERSON_DAYS[index])
        if not _has(db, Task, user.id):
            _seed_tasks(
                db,
                user,
                [
                    (f"{first_word} weekly plan", 3 + i, -20 * (i + 1), True, PublishingType.PUBLIC)
                    for i, first_word in enumerate(
                        ["Outline", "Review", "Prepare"][: 1 + index % 3]
                    )
                ]
                + [("Pending errand", 1, 30, False, PublishingType.PRIVATE)],
                now,
            )
        if not _has(db, Learning, user.id):
            title, takeaway, category = LEARNINGS[index % len(LEARNINGS)]
            _seed_learnings(db, user, [(title, takeaway, category)])
        if not _has(db, Goal, user.id):
            _seed_goals(
                db,
                user,
                [
                    (
                        f"{PEOPLE[index][1]}'s big goal",
                        "Keep the streak alive this quarter.",
                        None,
                        PublishingType.PUBLIC,
                    )
                ],
            )
        _seed_interests_and_profiles(
            db,
            user,
            [
                TEMPLATES[(index * 2) % len(TEMPLATES)][1],
                TEMPLATES[(index * 2 + 3) % len(TEMPLATES)][1],
            ],
            [("GITHUB", f"https://github.com/{user.username}")] if index % 2 == 0 else [],
        )

    _seed_interests_and_profiles(
        db,
        demo,
        ["Health & Fitness", "Learning & Education", "Productivity", "Mindfulness & Wellbeing"],
        [
            ("GITHUB", "https://github.com/upfler-demo"),
            ("TWITTER", "https://twitter.com/upfler_demo"),
            ("LINKEDIN", "https://www.linkedin.com/in/upfler-demo"),
        ],
    )

    if not _has(db, UserHabit, demo.id):
        _take_and_log_habits(db, demo, templates, units, DEMO_HABITS, rng, 45)
    if not _has(db, Task, demo.id):
        _seed_tasks(db, demo, DEMO_TASKS, now)
    if not _has(db, Goal, demo.id):
        _seed_goals(
            db,
            demo,
            [
                (
                    "Run a half marathon",
                    "Finish 21 km under 2 hours by December.",
                    "The miracle isn't that I finished. It's that I had the courage to start.",
                    PublishingType.PUBLIC,
                ),
                (
                    "Ship the Upfler mobile app",
                    "Beta to 50 testers before year end.",
                    None,
                    PublishingType.FRIENDS,
                ),
                (
                    "Read 24 books this year",
                    "Two per month, alternating fiction and non-fiction.",
                    "A reader lives a thousand lives.",
                    PublishingType.PRIVATE,
                ),
            ],
        )
    if not _has(db, Learning, demo.id):
        _seed_learnings(db, demo, LEARNINGS[:6])
    if not _has(db, ProgressTracker, demo.id):
        _seed_trackers(db, demo, rng)
    if not _has(db, FocusSession, demo.id):
        _seed_focus(db, demo, templates, rng)

    _seed_social_graph(db, demo, others)

    other_posts = []
    for index, user in enumerate(others[:6]):
        if _has(db, Post, user.id):
            continue
        kinds = [
            AttachmentType.HABIT_LOG,
            AttachmentType.LEARNING,
            AttachmentType.TASK,
            AttachmentType.GOAL,
        ]
        visibility = [PublishingType.PUBLIC, PublishingType.PUBLIC, PublishingType.FRIENDS][
            index % 3
        ]
        other_posts.extend(
            _seed_posts(
                db,
                user,
                [
                    (
                        f"Day update from {user.first_name}",
                        "Another solid day, staying consistent.",
                        visibility,
                        kinds[index % 4],
                    ),
                    (
                        "What worked for me this week",
                        "Small habits stacked together beat big bursts of motivation.",
                        PublishingType.PUBLIC,
                        kinds[(index + 1) % 4],
                    ),
                ],
            )
        )
    demo_posts = []
    if not _has(db, Post, demo.id):
        demo_posts = _seed_posts(
            db,
            demo,
            [
                (
                    "Morning run streak",
                    "Twelve days in a row and counting. The trick was laying out my shoes the night before.",
                    PublishingType.PUBLIC,
                    AttachmentType.HABIT_LOG,
                ),
                (
                    "Something I learned",
                    "Spaced repetition changed how I study.",
                    PublishingType.PUBLIC,
                    AttachmentType.LEARNING,
                ),
                (
                    "My big goal for the year",
                    "Telling friends makes it real.",
                    PublishingType.FRIENDS,
                    AttachmentType.GOAL,
                ),
                (
                    "Private note to self",
                    "Review this when motivation dips.",
                    PublishingType.PRIVATE,
                    AttachmentType.TASK,
                ),
            ],
        )
    if demo_posts or other_posts:
        _seed_reactions_and_bookmarks(db, demo, others, demo_posts, other_posts)

    _seed_treasure(db, demo)
    _seed_pets(db, demo)
    for user in others[:3]:
        _seed_pets(db, user)

    db.expire_all()
    return {"created": demo_created, "demo_user_id": str(demo.id), "others": len(others)}


def main() -> None:
    db = SessionLocal()
    try:
        result = run_demo(db)
        logger.info("Demo seed complete: %s", result)
        if result["created"]:
            logger.info("Demo login: %s / %s", DEMO_USERNAME, DEMO_PASSWORD)
    finally:
        db.close()


if __name__ == "__main__":
    main()
