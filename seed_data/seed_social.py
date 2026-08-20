import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.database import SessionLocal
from app.models.avatars import UserAvatar
from app.models.categories import Category
from app.models.follows import Follow
from app.models.goals import Goal
from app.models.learnings import Learning
from app.models.posts import AttachmentType, Post, PostAttachment, PostReaction, ReactionType
from app.models.tasks import Task
from app.models.user_interests import UserInterest
from app.models.users import AccountStatus, AccountType, User
from app.schemas.common_enums import PublishingType


def seed_social_data():
    db: Session = SessionLocal()
    try:
        # 1. 10 Rich Community Seed Users
        users_config = [
            {
                "username": "sarah_codes",
                "email": "sarah@upfler.dev",
                "first_name": "Sarah",
                "last_name": "Chen",
                "bio": "Full-stack engineer building daily habits. Obsessed with clean system architecture & deep focus.",
                "country_code": "US",
                "xp_points": 1780,
            },
            {
                "username": "alex_dev",
                "email": "alex@upfler.dev",
                "first_name": "Alex",
                "last_name": "Rivera",
                "bio": "Systems architect & productivity nerd. Writing PostgreSQL queries and shipping daily.",
                "country_code": "CA",
                "xp_points": 2450,
            },
            {
                "username": "elena_fit",
                "email": "elena@upfler.dev",
                "first_name": "Elena",
                "last_name": "Rostova",
                "bio": "Fitness athlete & continuous learner. Consistency in the gym and in the IDE.",
                "country_code": "DE",
                "xp_points": 1420,
            },
            {
                "username": "marcus_w",
                "email": "marcus@upfler.dev",
                "first_name": "Marcus",
                "last_name": "Wright",
                "bio": "Lead backend developer & avid reader. Reading 50 books a year.",
                "country_code": "GB",
                "xp_points": 1950,
            },
            {
                "username": "maya_lin",
                "email": "maya@upfler.dev",
                "first_name": "Maya",
                "last_name": "Lin",
                "bio": "Product designer & mindfulness practitioner. Habit stacking and morning routines.",
                "country_code": "SG",
                "xp_points": 1640,
            },
            {
                "username": "david_kim",
                "email": "david@upfler.dev",
                "first_name": "David",
                "last_name": "Kim",
                "bio": "AI researcher & deep work enthusiast. Minimizing context switches, maximizing breakthroughs.",
                "country_code": "KR",
                "xp_points": 2100,
            },
            {
                "username": "chloe_b",
                "email": "chloe@upfler.dev",
                "first_name": "Chloe",
                "last_name": "Bennett",
                "bio": "Frontend craftsman & design technologist. Polishing micro-interactions and animations.",
                "country_code": "AU",
                "xp_points": 1520,
            },
            {
                "username": "arjun_v",
                "email": "arjun@upfler.dev",
                "first_name": "Arjun",
                "last_name": "Verma",
                "bio": "DevOps lead & habit hacker. Automating infrastructure and morning cold plunges.",
                "country_code": "IN",
                "xp_points": 1890,
            },
            {
                "username": "sophia_m",
                "email": "sophia@upfler.dev",
                "first_name": "Sophia",
                "last_name": "Martinez",
                "bio": "Growth engineer & non-fiction enthusiast. Building high-leverage growth experiments.",
                "country_code": "ES",
                "xp_points": 1340,
            },
            {
                "username": "kenji_s",
                "email": "kenji@upfler.dev",
                "first_name": "Kenji",
                "last_name": "Sato",
                "bio": "Mobile engineer & marathon runner. 5AM daily runs and pixel-perfect native apps.",
                "country_code": "JP",
                "xp_points": 2250,
            },
        ]

        # Insert or update seed users
        user_records = {}
        for u in users_config:
            user = db.query(User).filter(User.username == u["username"]).first()
            if not user:
                user = User(
                    id=uuid.uuid4(),
                    username=u["username"],
                    email=u["email"],
                    first_name=u["first_name"],
                    last_name=u["last_name"],
                    password_hash=hash_password("Password@123"),
                    bio=u["bio"],
                    country_code=u["country_code"],
                    xp_points=u["xp_points"],
                    account_status=AccountStatus.ACTIVE,
                    account_type=AccountType.USER,
                    email_verified=True,
                )
                db.add(user)
                db.flush()

            # Ensure user has standard UserAvatar record
            user_av = db.query(UserAvatar).filter(UserAvatar.user_id == user.id).first()
            if not user_av:
                user_av = UserAvatar(
                    user_id=user.id,
                    loadout={"username": user.username},
                    svg_data="",
                    version=1,
                )
                db.add(user_av)

            user_records[u["username"]] = user

        # 3. Follow connections among all seeded users
        all_user_objs = list(user_records.values())
        for u1 in all_user_objs:
            for u2 in all_user_objs:
                if u1.id != u2.id:
                    existing_follow = (
                        db.query(Follow)
                        .filter(Follow.follower_id == u1.id, Follow.following_id == u2.id)
                        .first()
                    )
                    if not existing_follow:
                        db.add(Follow(follower_id=u1.id, following_id=u2.id))

        # Also connect mutually with all other existing users in the database
        all_existing_users = db.query(User).all()
        for ex_user in all_existing_users:
            if ex_user.username not in user_records:
                for seed_u in all_user_objs:
                    if not db.query(Follow).filter(Follow.follower_id == ex_user.id, Follow.following_id == seed_u.id).first():
                        db.add(Follow(follower_id=ex_user.id, following_id=seed_u.id))
                    if not db.query(Follow).filter(Follow.follower_id == seed_u.id, Follow.following_id == ex_user.id).first():
                        db.add(Follow(follower_id=seed_u.id, following_id=ex_user.id))

        # 4. User Interests
        categories = db.query(Category).all()
        if categories:
            for u in all_user_objs:
                for cat in categories[:4]:
                    if not db.query(UserInterest).filter(UserInterest.user_id == u.id, UserInterest.category_id == cat.id).first():
                        db.add(UserInterest(user_id=u.id, category_id=cat.id))

        # 5. Seed Learnings
        learnings_data = [
            {
                "user": user_records["alex_dev"],
                "title": "PostgreSQL Composite Index Ordering",
                "takeaway": "Rule of thumb for multi-column indices: place equality columns first, then range filter columns. Index column ordering drastically impacts query planner cost.",
                "category": "System Design",
            },
            {
                "user": user_records["sarah_codes"],
                "title": "Atomic Habits: Habit Stacking Trigger",
                "takeaway": "Stack new friction-heavy habits directly after well-established morning rituals (e.g. 'After I pour my morning coffee, I will write 5 lines of code').",
                "category": "Productivity",
            },
            {
                "user": user_records["elena_fit"],
                "title": "Progressive Overload vs Junk Volume",
                "takeaway": "Recovery and quality repetitions drive 90% of strength gains. Track weight and reps consistently rather than endlessly adding sets.",
                "category": "Fitness",
            },
            {
                "user": user_records["marcus_w"],
                "title": "Designing Data-Intensive Systems: Replication Lag",
                "takeaway": "Read-after-write consistency is vital when users modify their own data and immediately view the updated view.",
                "category": "Backend Engineering",
            },
            {
                "user": user_records["maya_lin"],
                "title": "Mindful Context Switching",
                "takeaway": "Leaving a 5-minute buffer between tasks reduces cognitive residue and prevents midday burnout.",
                "category": "Mindfulness",
            },
            {
                "user": user_records["david_kim"],
                "title": "Deep Work Rituals & Cognitive Flow",
                "takeaway": "Establishing a sacred 90-minute morning window with phone off leads to 3x more algorithmic breakthroughs than sporadic 8-hour days.",
                "category": "Deep Work",
            },
            {
                "user": user_records["kenji_s"],
                "title": "Zone 2 Cardio for Mental Stamina",
                "takeaway": "Low-intensity steady-state running enhances mitochondrial density and sustains high cognitive output through long coding days.",
                "category": "Fitness",
            },
        ]

        learning_objs = []
        for l_data in learnings_data:
            existing_l = db.query(Learning).filter(Learning.user_id == l_data["user"].id, Learning.title == l_data["title"]).first()
            if not existing_l:
                learning_entry = Learning(
                    id=uuid.uuid4(),
                    user_id=l_data["user"].id,
                    title=l_data["title"],
                    takeaway=l_data["takeaway"],
                    category=l_data["category"],
                )
                db.add(learning_entry)
                db.flush()
                learning_objs.append(learning_entry)
            else:
                learning_objs.append(existing_l)

        # 6. Seed Goals & Tasks
        goals_data = [
            {"user": user_records["sarah_codes"], "title": "Launch UpFler MVP to Beta Users"},
            {"user": user_records["elena_fit"], "title": "Complete 30-Day Mobility & Strength Challenge"},
            {"user": user_records["marcus_w"], "title": "Finish Reading 4 System Architecture Books"},
            {"user": user_records["david_kim"], "title": "Publish Transformer Architecture Research Paper"},
            {"user": user_records["kenji_s"], "title": "Sub-3:30 Marathon Training Cycle"},
        ]
        goal_objs = []
        for g_data in goals_data:
            g = db.query(Goal).filter(Goal.user_id == g_data["user"].id, Goal.title == g_data["title"]).first()
            if not g:
                g = Goal(
                    id=uuid.uuid4(),
                    user_id=g_data["user"].id,
                    title=g_data["title"],
                    publishing_type=PublishingType.PUBLIC,
                )
                db.add(g)
                db.flush()
            goal_objs.append(g)

        tasks_data = [
            {"user": user_records["sarah_codes"], "title": "Deploy Redis caching layer & database indexes", "completed": True},
            {"user": user_records["alex_dev"], "title": "Optimize slow queries for analytics endpoint", "completed": True},
            {"user": user_records["maya_lin"], "title": "Review UX micro-interactions and dark mode palette", "completed": True},
            {"user": user_records["david_kim"], "title": "Benchmark quantized model latency across devices", "completed": True},
            {"user": user_records["chloe_b"], "title": "Ship responsive pixel avatar rendering pipeline", "completed": True},
        ]
        task_objs = []
        for t_data in tasks_data:
            t = db.query(Task).filter(Task.user_id == t_data["user"].id, Task.title == t_data["title"]).first()
            if not t:
                t = Task(
                    id=uuid.uuid4(),
                    user_id=t_data["user"].id,
                    title=t_data["title"],
                    completed=t_data["completed"],
                    publishing_type=PublishingType.PUBLIC,
                )
                db.add(t)
                db.flush()
            task_objs.append(t)

        # 7. Seed Posts with Markdown & Relational Attachments
        now = datetime.now(UTC)
        posts_data = [
            {
                "user": user_records["sarah_codes"],
                "title": "Completed 2-Hour Deep Focus Sprint",
                "content": (
                    "Wrapped up **2 focused hours** of backend query optimization today! Zero distractions.\n\n"
                    "- [x] Refactored feed retrieval query\n"
                    "- [x] Added composite B-Tree index on `(post_id, user_id)`\n"
                    "- [x] Benchmark throughput improved by `3.4x`\n\n"
                    "> Focus isn't about saying yes to the thing you've gotta focus on. It's about saying no to the hundred other good ideas."
                ),
                "created_at": now - timedelta(minutes=25),
                "publishing_type": PublishingType.PUBLIC,
                "attachments": [
                    {
                        "type": AttachmentType.HABIT_LOG,
                        "snapshot": {
                            "habit_name": "Deep Work Focus Blocks",
                            "logged_value": 120,
                            "target_value": 120,
                            "unit": "mins",
                            "streak_days": 14,
                        },
                    },
                    {
                        "type": AttachmentType.TASK,
                        "task_id": task_objs[0].id,
                        "snapshot": {
                            "task_id": str(task_objs[0].id),
                            "title": task_objs[0].title,
                            "completed": True,
                        },
                    },
                ],
                "reactions": [ReactionType.FIRE, ReactionType.CLAP, ReactionType.ROCKET],
            },
            {
                "user": user_records["alex_dev"],
                "title": "Key Principle: PostgreSQL Index Column Ordering",
                "content": (
                    "TIL how much composite index column order matters in PostgreSQL when combining equality and range filters.\n\n"
                    "```sql\n"
                    "-- Correct index ordering:\n"
                    "CREATE INDEX idx_logs_user_date ON habit_loggings (user_id, date);\n"
                    "```\n\n"
                    "Always put the equality match column first before range scans!"
                ),
                "created_at": now - timedelta(hours=2),
                "publishing_type": PublishingType.PUBLIC,
                "attachments": [
                    {
                        "type": AttachmentType.LEARNING,
                        "learning_id": learning_objs[0].id,
                        "snapshot": {
                            "title": learning_objs[0].title,
                            "takeaway": learning_objs[0].takeaway,
                            "category": learning_objs[0].category,
                        },
                    }
                ],
                "reactions": [ReactionType.FIRE, ReactionType.CLAP, ReactionType.INSPIRED],
            },
            {
                "user": user_records["elena_fit"],
                "title": "Milestone: 30-Day Fitness Consistency",
                "content": (
                    "Hit **30 consecutive days** of morning mobility & strength training! 🔥\n\n"
                    "Energy levels throughout the workday have noticeably skyrocketed. Key lessons learned:\n"
                    "1. Prep workout gear the night before.\n"
                    "2. 20 minutes of daily consistency beats 2 hours once a week.\n"
                    "3. Sleep quality improved dramatically."
                ),
                "created_at": now - timedelta(hours=5),
                "publishing_type": PublishingType.PUBLIC,
                "attachments": [
                    {
                        "type": AttachmentType.GOAL,
                        "goal_id": goal_objs[1].id,
                        "snapshot": {
                            "goal_id": str(goal_objs[1].id),
                            "title": goal_objs[1].title,
                            "completed": True,
                        },
                    },
                    {
                        "type": AttachmentType.HABIT_LOG,
                        "snapshot": {
                            "habit_name": "Stretching / Mobility Routine",
                            "logged_value": 30,
                            "target_value": 30,
                            "unit": "mins",
                            "streak_days": 30,
                        },
                    },
                ],
                "reactions": [ReactionType.FIRE, ReactionType.ROCKET, ReactionType.CLAP, ReactionType.INSPIRED],
            },
            {
                "user": user_records["david_kim"],
                "title": "Research Sprint: Attention Heads Pruning",
                "content": (
                    "Deep morning session experimenting with cross-attention pruning.\n\n"
                    "Turned off all notifications from 7:00 AM to 11:30 AM. Zero friction, total immersion. Here is what we learned:\n\n"
                    "- 30% of attention heads in middle layers can be pruned without loss in perplexity\n"
                    "- Inference memory footprint dropped by 22%"
                ),
                "created_at": now - timedelta(hours=7),
                "publishing_type": PublishingType.PUBLIC,
                "attachments": [
                    {
                        "type": AttachmentType.LEARNING,
                        "learning_id": learning_objs[5].id,
                        "snapshot": {
                            "title": learning_objs[5].title,
                            "takeaway": learning_objs[5].takeaway,
                            "category": learning_objs[5].category,
                        },
                    },
                    {
                        "type": AttachmentType.TASK,
                        "task_id": task_objs[3].id,
                        "snapshot": {
                            "task_id": str(task_objs[3].id),
                            "title": task_objs[3].title,
                            "completed": True,
                        },
                    },
                ],
                "reactions": [ReactionType.FIRE, ReactionType.ROCKET, ReactionType.INSPIRED],
            },
            {
                "user": user_records["marcus_w"],
                "title": "Accountability Retro: Habit Stacking Wins",
                "content": (
                    "Sharing a quick productivity retro with the community.\n\n"
                    "Stacking my morning walk immediately after coffee eliminated all morning procrastination friction.\n\n"
                    "- [x] Morning breathwork\n"
                    "- [x] Read 25 pages of DDIA\n"
                    "- [x] 10k daily steps cleared"
                ),
                "created_at": now - timedelta(hours=8),
                "publishing_type": PublishingType.PUBLIC,
                "attachments": [
                    {
                        "type": AttachmentType.LEARNING,
                        "learning_id": learning_objs[1].id,
                        "snapshot": {
                            "title": learning_objs[1].title,
                            "takeaway": learning_objs[1].takeaway,
                            "category": learning_objs[1].category,
                        },
                    },
                    {
                        "type": AttachmentType.HABIT_LOG,
                        "snapshot": {
                            "habit_name": "Read Non-Fiction Books",
                            "logged_value": 25,
                            "target_value": 20,
                            "unit": "pgs",
                            "streak_days": 8,
                        },
                    },
                ],
                "reactions": [ReactionType.CLAP, ReactionType.INSPIRED],
            },
            {
                "user": user_records["kenji_s"],
                "title": "Morning 12km Zone 2 Run Completed",
                "content": (
                    "Crushed a crisp 12km run before opening my laptop! 🏃‍♂️💨\n\n"
                    "Heart rate strictly locked at 135 bpm. Setting high physical momentum early makes tough debugging problems feel effortless."
                ),
                "created_at": now - timedelta(hours=10),
                "publishing_type": PublishingType.PUBLIC,
                "attachments": [
                    {
                        "type": AttachmentType.LEARNING,
                        "learning_id": learning_objs[6].id,
                        "snapshot": {
                            "title": learning_objs[6].title,
                            "takeaway": learning_objs[6].takeaway,
                            "category": learning_objs[6].category,
                        },
                    },
                    {
                        "type": AttachmentType.GOAL,
                        "goal_id": goal_objs[4].id,
                        "snapshot": {
                            "goal_id": str(goal_objs[4].id),
                            "title": goal_objs[4].title,
                            "completed": False,
                        },
                    },
                ],
                "reactions": [ReactionType.FIRE, ReactionType.CLAP, ReactionType.ROCKET],
            },
            {
                "user": user_records["maya_lin"],
                "title": "Design Systems & Focus Flow",
                "content": (
                    "Finished auditing the design tokens for our dark mode palette!\n\n"
                    "High contrast elements combined with soft border highlights (`#1e2330`) make lengthy coding sessions much easier on the eyes."
                ),
                "created_at": now - timedelta(hours=14),
                "publishing_type": PublishingType.PUBLIC,
                "attachments": [
                    {
                        "type": AttachmentType.TASK,
                        "task_id": task_objs[2].id,
                        "snapshot": {
                            "task_id": str(task_objs[2].id),
                            "title": task_objs[2].title,
                            "completed": True,
                        },
                    }
                ],
                "reactions": [ReactionType.ROCKET, ReactionType.INSPIRED],
            },
        ]

        post_count = 0
        for p_data in posts_data:
            existing_post = db.query(Post).filter(Post.user_id == p_data["user"].id, Post.title == p_data["title"]).first()
            if not existing_post:
                post = Post(
                    id=uuid.uuid4(),
                    user_id=p_data["user"].id,
                    title=p_data["title"],
                    content=p_data["content"],
                    publishing_type=p_data["publishing_type"],
                    created_at=p_data["created_at"],
                )
                db.add(post)
                db.flush()

                for att in p_data["attachments"]:
                    attachment = PostAttachment(
                        id=uuid.uuid4(),
                        post_id=post.id,
                        attachment_type=att["type"],
                        learning_id=att.get("learning_id"),
                        goal_id=att.get("goal_id"),
                        task_id=att.get("task_id"),
                        snapshot_data=att.get("snapshot"),
                    )
                    db.add(attachment)

                # Add reactions from distinct other users (1 reaction per user)
                available_reactors = [u for u in all_user_objs if u.id != p_data["user"].id]
                for r_idx, r_type in enumerate(p_data["reactions"]):
                    if r_idx < len(available_reactors):
                        reactor = available_reactors[r_idx]
                        db.add(
                            PostReaction(
                                id=uuid.uuid4(),
                                post_id=post.id,
                                user_id=reactor.id,
                                reaction_type=r_type,
                            )
                        )
                post_count += 1

        db.commit()
        print(f"Successfully seeded {len(user_records)} users, {len(learning_objs)} learnings, and {post_count} rich posts with attachments!")
    except Exception as e:
        db.rollback()
        print(f"Error seeding social data: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed_social_data()
