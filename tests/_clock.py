from app.utils.dates import local_today


def utc_today():
    return local_today("UTC")


def on_time(day):
    from datetime import UTC, datetime, time

    return datetime.combine(day, time(12), tzinfo=UTC)


def mark_logs_on_time(db, template_id, today=None):
    from app.models.habits.habit_loggings import HabitLogging
    from app.models.habits.user_habits import UserHabit
    from app.services.streaks import recompute_streak

    db.expire_all()
    for row in db.query(HabitLogging).filter(HabitLogging.template_id == template_id):
        row.created_at = on_time(row.date)
    db.flush()
    for user_habit in db.query(UserHabit).filter(UserHabit.template_id == template_id):
        recompute_streak(db, user_habit, today or utc_today())
    db.commit()
