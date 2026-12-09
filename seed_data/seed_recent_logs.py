import datetime
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.database import SessionLocal
from app.models.habits.habit_loggings import HabitLogging, Status
from app.models.habits.habit_templates import HabitTemplate
from app.models.habits.user_habits import UserHabit
from app.models.users import User


def seed_recent_logs():
    db: Session = SessionLocal()
    try:
        user = (
            db.query(User).filter(User.username == "anubhavchoubey1579").first()
            or db.query(User).first()
        )
        if not user:
            print("No user found.")
            return

        print(f"Seeding recent logs for user: {user.username} ({user.id})")

        habits = (
            db.query(UserHabit, HabitTemplate)
            .join(HabitTemplate, UserHabit.template_id == HabitTemplate.id)
            .filter(UserHabit.user_id == user.id)
            .all()
        )

        today = datetime.date.today()

        for uh, ht in habits:
            target = uh.target_value or 1.0
            print(f"Habit: {ht.name} (target: {target})")

            # Determine streak and days to seed
            if "Hydration" in ht.name:
                streak_days = 25
                today_completed = True
                today_val = target
            elif "Meditation" in ht.name:
                streak_days = 8
                today_completed = True
                today_val = target
            elif "Deep Work" in ht.name:
                streak_days = 14
                today_completed = False  # Partial today (50%)
                today_val = target * 0.5
            elif "Gym" in ht.name:
                streak_days = 12
                today_completed = True
                today_val = target
            elif "Evening" in ht.name:
                streak_days = 14
                today_completed = True
                today_val = target
            elif "Read" in ht.name:
                streak_days = 19
                today_completed = False  # Unlogged today (0)
                today_val = 0.0
            else:
                streak_days = 10
                today_completed = True
                today_val = target

            # Seed past 20 days
            for offset in range(20, -1, -1):
                log_date = today - datetime.timedelta(days=offset)

                if offset == 0:
                    # Today
                    if today_val > 0:
                        val = today_val
                        st = Status.COMPLETE if today_completed else Status.INCOMPLETE
                    else:
                        continue  # Not logged today
                elif offset <= streak_days:
                    # Within active streak
                    val = target
                    st = Status.COMPLETE
                else:
                    # Before active streak
                    if offset == streak_days + 1:
                        # Day that broke the streak
                        val = target * 0.2
                        st = Status.INCOMPLETE
                    else:
                        val = target
                        st = Status.COMPLETE

                stmt = (
                    insert(HabitLogging)
                    .values(
                        user_id=user.id,
                        template_id=ht.id,
                        value=float(val),
                        date=log_date,
                        status=st,
                        log_note=f"Seeded log for {log_date}",
                    )
                    .on_conflict_do_update(
                        constraint="template_user_date_uc",
                        set_={
                            "value": float(val),
                            "status": st,
                            "log_note": f"Seeded log for {log_date}",
                        },
                    )
                )
                db.execute(stmt)

            # Update UserHabit streak count
            uh.current_streak_count = streak_days
            uh.longest_streak_count = max(uh.longest_streak_count or 0, streak_days)
            uh.last_logged_date = today if today_val > 0 else (today - datetime.timedelta(days=1))
            db.add(uh)

        db.commit()
        print("Successfully seeded habit logs and updated streaks!")

    except Exception as e:
        db.rollback()
        print(f"Error seeding logs: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed_recent_logs()
