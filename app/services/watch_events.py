from uuid import UUID

from sqlalchemy.orm import Session

from app.core.observability import observability
from app.models.focus import FocusMode, FocusSession, UserFocusSettings
from app.models.habits.habit_loggings import HabitLogging
from app.models.tasks import Task
from app.models.users import User
from app.schemas.focus import FocusSettingsUpdate
from app.schemas.habits import HabitLogPostRequest

PLATFORM = {"platform": "watch"}


def _capture(user: User, event: str, properties: dict | None = None, timestamp=None) -> None:
    observability.capture(event, str(user.id), {**PLATFORM, **(properties or {})}, timestamp)


def logged_value(db: Session, user: User, request: HabitLogPostRequest) -> float:
    value = (
        db.query(HabitLogging.value)
        .filter(
            HabitLogging.user_id == user.id,
            HabitLogging.template_id == request.template_id,
            HabitLogging.date == request.date,
        )
        .scalar()
    )
    return value or 0


def habit_log_changed(user: User, template_id: UUID, previous: float, current: float) -> None:
    if current == previous:
        return
    event = "habit_logged" if current > previous else "habit_log_undone"
    _capture(user, event, {"template_id": str(template_id), "source": "watch"})


def task_created(user: User, task: Task) -> None:
    _capture(user, "task_created", {"has_due_date": task.end_time is not None})
    if task.completed:
        task_completed(user, task)


def task_completed(user: User, task: Task) -> None:
    _capture(user, "task_completed", {"task_id": str(task.id)})


def task_completion_state(db: Session, user: User, task_id: UUID) -> bool | None:
    return db.query(Task.completed).filter(Task.id == task_id, Task.user_id == user.id).scalar()


def focus_session(user: User, session: FocusSession) -> None:
    if session.mode != FocusMode.FOCUS:
        return
    mode = session.kind.lower()
    has_habit = session.template_id is not None
    _capture(
        user, "focus_session_started", {"mode": mode, "has_habit": has_habit}, session.started_at
    )
    _capture(
        user,
        "focus_session_completed",
        {
            "mode": mode,
            "duration_min": round(session.duration_seconds / 60),
            "early_stop": not session.completed,
            "has_habit": has_habit,
        },
        session.ended_at,
    )


def focus_habit_changed(user: User, previous: UUID | None, request: FocusSettingsUpdate) -> None:
    template_id = request.default_template_id
    if template_id is None or template_id == previous:
        return
    _capture(user, "habit_attached", {"surface": "focus", "template_id": str(template_id)})


def focus_habit(db: Session, user: User) -> UUID | None:
    return (
        db.query(UserFocusSettings.default_template_id)
        .filter(UserFocusSettings.user_id == user.id)
        .scalar()
    )
