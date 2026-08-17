import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.database import SessionLocal
from app.models.avatars import Avatar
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
        # 1. Avatars
        avatar_urls = [
            "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=150&auto=format&fit=crop&q=80",
            "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=150&auto=format&fit=crop&q=80",
            "https://images.unsplash.com/photo-1494790108377-be9c29b29330?w=150&auto=format&fit=crop&q=80",
            "https://images.unsplash.com/photo-1500648767791-00dcc994a43e?w=150&auto=format&fit=crop&q=80",
            "https://images.unsplash.com/photo-1517841905240-472988babdf9?w=150&auto=format&fit=crop&q=80",
        ]
        avatar_map = {}
        for idx, url in enumerate(avatar_urls):
            av = db.query(Avatar).filter(Avatar.url == url).first()
            if not av:
                av = Avatar(id=uuid.uuid4(), url=url)
                db.add(av)
                db.flush()
            avatar_map[idx] = av

        # 2. Seed Users
        users_config = [
            {
                "username": "sarah_codes",
                "email": "sarah@upfler.dev",
                "first_name": "Sarah",
                "last_name": "Chen",
                "bio": "Full-stack engineer building daily habits. Obsessed with clean system architecture & deep focus.",
                "country_code": "US",
                "xp_points": 780,
                "avatar_id": avatar_map[0].id,
            },
            {
                "username": "alex_dev",
                "email": "alex@upfler.dev",
                "first_name": "Alex",
                "last_name": "Rivera",
                "bio": "Systems architect & productivity nerd. Writing PostgreSQL queries and shipping daily.",
                "country_code": "CA",
                "xp_points": 1450,
                "avatar_id": avatar_map[1].id,
            },
            {
                "username": "elena_fit",
                "email": "elena@upfler.dev",
                "first_name": "Elena",
                "last_name": "Rostova",
                "bio": "Fitness athlete & continuous learner. Consistency in the gym and in the IDE.",
                "country_code": "DE",
                "xp_points": 420,
                "avatar_id": avatar_map[2].id,
            },
            {
                "username": "marcus_w",
                "email": "marcus@upfler.dev",
                "first_name": "Marcus",
                "last_name": "Wright",
                "bio": "Lead backend developer & avid reader. Reading 50 books a year.",
                "country_code": "GB",
                "xp_points": 950,
                "avatar_id": avatar_map[3].id,
            },
            {
                "username": "maya_lin",
                "email": "maya@upfler.dev",
                "first_name": "Maya",
                "last_name": "Lin",
                "bio": "Product designer & mindfulness practitioner. Habit stacking and morning routines.",
                "country_code": "SG",
                "xp_points": 640,
                "avatar_id": avatar_map[4].id,
            },
        ]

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
                    avatar_id=u["avatar_id"],
                    email_verified=True,
                )
                db.add(user)
                db.flush()
            user_records[u["username"]] = user

        # 3. Follow connections among users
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

        # Also connect with the first existing user in the database (e.g. current dev user)
        existing_owner = db.query(User).filter(~User.username.in_(user_records.keys())).first()
        if existing_owner:
            for seed_u in all_user_objs:
                if not db.query(Follow).filter(Follow.follower_id == existing_owner.id, Follow.following_id == seed_u.id).first():
                    db.add(Follow(follower_id=existing_owner.id, following_id=seed_u.id))
                if not db.query(Follow).filter(Follow.follower_id == seed_u.id, Follow.following_id == existing_owner.id).first():
                    db.add(Follow(follower_id=seed_u.id, following_id=existing_owner.id))

        # 4. User Interests
        categories = db.query(Category).all()
        if categories:
            for u in all_user_objs:
                for cat in categories[:3]:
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
                "user": user_records["maya_lin"],
                "title": "Design Systems & Focus Flow",
                "content": (
                    "Finished auditing the design tokens for our dark mode palette!\n\n"
                    "High contrast elements combined with soft border highlights (`#1e2330`) make lengthy coding sessions much easier on the eyes."
                ),
                "created_at": now - timedelta(hours=12),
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
