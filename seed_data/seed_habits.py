import uuid

from sqlalchemy.orm import Session

from app.db.database import SessionLocal
from app.models.categories import Category
from app.models.habits.habit_templates import HabitTemplate, HabitType
from app.models.units import Unit
from app.models.users import User


def seed_habits_and_units():
    db: Session = SessionLocal()
    try:
        # 1. Seed Units
        units_data = [
            {"name": "Minutes", "abbreviation": "mins", "min_value": 1.0, "max_value": 1440.0, "step_size": 5.0},
            {"name": "Hours", "abbreviation": "hrs", "min_value": 0.5, "max_value": 24.0, "step_size": 0.5},
            {"name": "Pages", "abbreviation": "pgs", "min_value": 1.0, "max_value": 1000.0, "step_size": 1.0},
            {"name": "Kilometers", "abbreviation": "km", "min_value": 0.1, "max_value": 100.0, "step_size": 0.5},
            {"name": "Steps", "abbreviation": "steps", "min_value": 100.0, "max_value": 100000.0, "step_size": 500.0},
            {"name": "Liters", "abbreviation": "L", "min_value": 0.25, "max_value": 10.0, "step_size": 0.25},
            {"name": "Glasses", "abbreviation": "glasses", "min_value": 1.0, "max_value": 20.0, "step_size": 1.0},
            {"name": "Reps", "abbreviation": "reps", "min_value": 1.0, "max_value": 500.0, "step_size": 5.0},
            {"name": "Times", "abbreviation": "times", "min_value": 1.0, "max_value": 50.0, "step_size": 1.0},
            {"name": "Sessions", "abbreviation": "sessions", "min_value": 1.0, "max_value": 10.0, "step_size": 1.0},
            {"name": "Words", "abbreviation": "words", "min_value": 50.0, "max_value": 20000.0, "step_size": 50.0},
        ]

        unit_map = {}
        for u in units_data:
            existing = db.query(Unit).filter(Unit.name == u["name"]).first()
            if not existing:
                unit = Unit(
                    id=uuid.uuid4(),
                    name=u["name"],
                    abbreviation=u["abbreviation"],
                    min_value=u["min_value"],
                    max_value=u["max_value"],
                    step_size=u["step_size"]
                )
                db.add(unit)
                db.flush()
                unit_map[u["name"]] = unit
            else:
                unit_map[u["name"]] = existing

        # 2. Get Categories
        categories = db.query(Category).all()
        cat_map = {c.name: c for c in categories}

        # 3. Get Default Creator User
        admin_user = db.query(User).first()
        if not admin_user:
            print("No user found to assign as creator.")
            return

        # 4. Seed Habit Templates
        template_seeds = [
            # Health & Fitness
            ("Morning Jog / Run", "Health & Fitness", "Kilometers", HabitType.POSITIVE),
            ("Gym Strength Workout", "Health & Fitness", "Minutes", HabitType.POSITIVE),
            ("Daily Hydration Goal", "Health & Fitness", "Liters", HabitType.POSITIVE),
            ("10,000 Daily Steps", "Health & Fitness", "Steps", HabitType.POSITIVE),
            ("Core & Abs Routine", "Health & Fitness", "Reps", HabitType.POSITIVE),
            ("Stretching / Mobility Routine", "Health & Fitness", "Minutes", HabitType.POSITIVE),

            # Learning & Education
            ("Read Non-Fiction Books", "Learning & Education", "Pages", HabitType.POSITIVE),
            ("Deep Code Practice / LeetCode", "Learning & Education", "Minutes", HabitType.POSITIVE),
            ("Language Practice", "Learning & Education", "Minutes", HabitType.POSITIVE),
            ("Read Technical Articles", "Learning & Education", "Times", HabitType.POSITIVE),
            ("Online Course Lesson", "Learning & Education", "Sessions", HabitType.POSITIVE),

            # Productivity
            ("Deep Work Focus Blocks", "Productivity", "Hours", HabitType.POSITIVE),
            ("Zero Inbox Daily Review", "Productivity", "Times", HabitType.POSITIVE),
            ("Daily Task Planning", "Productivity", "Sessions", HabitType.POSITIVE),
            ("Evening Shutdown Routine", "Productivity", "Times", HabitType.POSITIVE),
            ("Pomodoro Focus Rounds", "Productivity", "Sessions", HabitType.POSITIVE),

            # Mindfulness & Wellbeing
            ("Morning Meditation / Breathwork", "Mindfulness & Wellbeing", "Minutes", HabitType.POSITIVE),
            ("Gratitude Journaling", "Mindfulness & Wellbeing", "Words", HabitType.POSITIVE),
            ("Cold Shower / Ice Bath", "Mindfulness & Wellbeing", "Minutes", HabitType.POSITIVE),
            ("Screen-Free Wind Down Before Bed", "Mindfulness & Wellbeing", "Hours", HabitType.POSITIVE),
            ("Walk in Nature", "Mindfulness & Wellbeing", "Minutes", HabitType.POSITIVE),

            # Career & Professional
            ("Network & Connect with Peers", "Career & Professional", "Times", HabitType.POSITIVE),
            ("Document Daily Accomplishments", "Career & Professional", "Sessions", HabitType.POSITIVE),
            ("Share Learnings Publicly", "Career & Professional", "Times", HabitType.POSITIVE),

            # Creativity & Arts
            ("Creative Writing Practice", "Creativity & Arts", "Words", HabitType.POSITIVE),
            ("Sketching / Design Exploration", "Creativity & Arts", "Minutes", HabitType.POSITIVE),
            ("Music Instrument Practice", "Creativity & Arts", "Minutes", HabitType.POSITIVE),

            # Finance & Budgeting
            ("Log Daily Expenses", "Finance & Budgeting", "Times", HabitType.POSITIVE),
            ("No Impulse Purchases", "Finance & Budgeting", "Times", HabitType.POSITIVE),
            ("Weekly Budget Review", "Finance & Budgeting", "Sessions", HabitType.POSITIVE),

            # Home & Organization
            ("Make the Bed", "Home & Organization", "Times", HabitType.POSITIVE),
            ("15-Minute Home Reset & Declutter", "Home & Organization", "Minutes", HabitType.POSITIVE),
            ("Cook a Fresh Healthy Meal", "Home & Organization", "Times", HabitType.POSITIVE),
        ]

        created_count = 0
        for name, cat_name, unit_name, habit_type in template_seeds:
            cat = cat_map.get(cat_name)
            unit = unit_map.get(unit_name)
            if not cat or not unit:
                print(f"Skipping {name}: category ({cat_name}) or unit ({unit_name}) not found")
                continue

            existing_tpl = db.query(HabitTemplate).filter(HabitTemplate.name == name).first()
            if not existing_tpl:
                tpl = HabitTemplate(
                    id=uuid.uuid4(),
                    category_id=cat.id,
                    creator_id=admin_user.id,
                    name=name,
                    habit_type=habit_type,
                    is_approved=True,
                    unit_id=unit.id,
                )
                db.add(tpl)
                created_count += 1

        db.commit()
        print(f"Successfully seeded {created_count} habit templates across {len(categories)} categories!")
    except Exception as e:
        db.rollback()
        print(f"Error seeding habit templates: {e}")
        raise
    finally:
        db.close()

if __name__ == "__main__":
    seed_habits_and_units()
