from app.models.follows import Follow
from sqlalchemy.orm import Session


def is_users_friends(db: Session, user_id: str, other_user_id: str):
    user_follows_other = (
        db.query(Follow)
        .filter((Follow.follower_id == user_id), (Follow.following_id == other_user_id))
        .first()
    )
    other_follows_user = (
        db.query(Follow)
        .filter((Follow.following_id == user_id), (Follow.follower_id == other_user_id))
        .first()
    )

    return bool(other_follows_user and user_follows_other)


def users_follow_status(db: Session, user_id: str, other_user_id: str):
    user_follows_other = (
        db.query(Follow)
        .filter((Follow.follower_id == user_id), (Follow.following_id == other_user_id))
        .first()
    )
    other_follows_user = (
        db.query(Follow)
        .filter((Follow.following_id == user_id), (Follow.follower_id == other_user_id))
        .first()
    )

    return {
        "you_follow": bool(user_follows_other),
        "follows_you": bool(other_follows_user),
        "friends": bool(other_follows_user and user_follows_other),
    }
