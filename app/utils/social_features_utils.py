from app.models.follows import Follow
from app.models.users import User
from app.models.avatars import Avatar
from sqlalchemy.orm import Session, aliased
from sqlalchemy import func, exists, literal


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


def build_followers_query(db: Session, target_user_id: str, current_user_id: str):
    """Returns a query of users who follow `target_user_id`,
    annotated with whether `current_user_id` follows them back."""
    FollowBack = aliased(Follow)
    return (
        db.query(
            User.username.label("username"),
            func.concat_ws(" ", User.first_name, User.last_name).label("name"),
            Avatar.url.label("avatar_url"),
            exists()
            .where(FollowBack.follower_id == current_user_id)
            .where(FollowBack.following_id == User.id)
            .label("you_follow"),
            literal(True).label("follows_you"),
        )
        .select_from(Follow)
        .filter(Follow.following_id == target_user_id)
        .join(User, User.id == Follow.follower_id)
        .join(Avatar, User.avatar_id == Avatar.id)
    )


def build_followings_query(db: Session, target_user_id: str, current_user_id: str):
    """Returns a query of users that `target_user_id` follows,
    annotated with whether they follow `current_user_id` back."""
    FollowBack = aliased(Follow)
    return (
        db.query(
            User.username.label("username"),
            func.concat_ws(" ", User.first_name, User.last_name).label("name"),
            Avatar.url.label("avatar_url"),
            literal(True).label("you_follow"),
            exists()
            .where(FollowBack.follower_id == User.id)
            .where(FollowBack.following_id == current_user_id)
            .label("follows_you"),
        )
        .select_from(Follow)
        .filter(Follow.follower_id == target_user_id)
        .join(User, User.id == Follow.following_id)
        .join(Avatar, User.avatar_id == Avatar.id)
    )
