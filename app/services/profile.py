from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.follows import Follow
from app.models.goals import Goal
from app.models.habits.user_habits import UserHabit
from app.models.learnings import Learning
from app.models.social_profiles import SocialProfile
from app.models.tasks import Task
from app.models.trackers import ProgressTracker
from app.models.users import User
from app.services.categories import get_user_categories
from app.services.goals import get_user_goals
from app.services.habits import (
    adjust_streaks,
    get_user_habit_progress,
    get_user_habit_templates,
)
from app.services.learnings import get_profile_learnings
from app.services.social import users_follow_status
from app.services.tasks import get_user_tasks
from app.services.trackers import get_profile_trackers
from app.services.visibility import get_publishing_status_wise_data
from app.services.xp import get_xp_status
from app.utils.dates import local_today

PROFILE_COLLECTION_LIMIT = 100


def get_follow_counts(db: Session, user_id: UUID) -> dict:
    following = db.query(func.count(Follow.id)).filter(Follow.follower_id == user_id).scalar() or 0
    followers = db.query(func.count(Follow.id)).filter(Follow.following_id == user_id).scalar() or 0
    return {"following": following, "followers": followers}


ANONYMOUS_FOLLOW_STATUS = {"you_follow": False, "follows_you": False, "friends": False}


def build_user_profile(db: Session, viewer: User | None, target: User) -> dict:
    mine = viewer is not None and viewer.id == target.id
    follow_status = (
        users_follow_status(db, viewer.id, target.id) if viewer else ANONYMOUS_FOLLOW_STATUS
    )
    is_friend = follow_status["friends"] or mine

    avatar = target.user_avatar
    avatar_url = avatar.svg_data if avatar and avatar.svg_data else None

    counts = get_follow_counts(db, target.id)

    today = local_today(target.timezone)
    user_progress = get_publishing_status_wise_data(
        get_user_habit_progress(db, target),
        UserHabit.publishing_type,
        PROFILE_COLLECTION_LIMIT,
        mine=mine,
        friends=is_friend,
    )
    for items in user_progress.values():
        adjust_streaks(items, today)

    return {
        "mine": mine,
        "username": target.username,
        "name": target.name,
        "bio": target.bio,
        "country_code": target.country_code or "",
        "avatar_url": avatar_url,
        "following": counts["following"],
        "followers": counts["followers"],
        "follows_you": follow_status["follows_you"],
        "you_follow": follow_status["you_follow"],
        "interests": get_user_categories(db, target.id),
        "xp_status": get_xp_status(db, cur_xp=target.xp_points),
        "social_profiles": (
            db.query(SocialProfile)
            .filter(SocialProfile.user_id == target.id)
            .limit(PROFILE_COLLECTION_LIMIT)
            .all()
        ),
        "habit_templates": (
            get_user_habit_templates(
                db, target.id, approved_only=not mine, viewer_id=target.id if mine else None
            )
            .limit(PROFILE_COLLECTION_LIMIT)
            .all()
        ),
        "user_progress": user_progress,
        "goals": get_publishing_status_wise_data(
            get_user_goals(db, target.id),
            Goal.publishing_type,
            PROFILE_COLLECTION_LIMIT,
            mine=mine,
            friends=is_friend,
        ),
        "tasks": get_publishing_status_wise_data(
            get_user_tasks(db, target.id),
            Task.publishing_type,
            PROFILE_COLLECTION_LIMIT,
            mine=mine,
            friends=is_friend,
        ),
        "progress_trackers": get_publishing_status_wise_data(
            get_profile_trackers(db, target.id),
            ProgressTracker.publishing_type,
            PROFILE_COLLECTION_LIMIT,
            mine=mine,
            friends=is_friend,
        ),
        "learnings": get_publishing_status_wise_data(
            get_profile_learnings(db, target.id),
            Learning.publishing_type,
            PROFILE_COLLECTION_LIMIT,
            mine=mine,
            friends=is_friend,
        ),
    }
