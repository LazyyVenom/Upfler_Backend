from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models.avatars import UserAvatar
from app.models.follows import Follow
from app.models.posts import Post
from app.models.social_profiles import SocialProfile
from app.models.users import AccountStatus, User
from app.schemas.account import SocialProfileItem, SocialProfileResponse


def _lock_user(db: Session, user: User) -> None:
    db.refresh(user, with_for_update=True)


def replace_social_profiles(
    db: Session, user: User, items: list[SocialProfileItem]
) -> list[SocialProfileResponse]:
    _lock_user(db, user)
    db.query(SocialProfile).filter(SocialProfile.user_id == user.id).delete()
    rows = [
        SocialProfile(user_id=user.id, platform=item.platform, url=str(item.url)) for item in items
    ]
    db.add_all(rows)
    db.flush()
    response = [SocialProfileResponse.model_validate(row) for row in rows]
    db.commit()
    return response


def _require_password(user: User, password: str | None) -> None:
    if user.password_hash and not verify_password(password or "", user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")


def change_password(db: Session, user: User, current: str | None, new: str) -> None:
    _lock_user(db, user)
    _require_password(user, current)
    user.password_hash = hash_password(new)
    user.token_version = (user.token_version or 0) + 1
    db.commit()


def delete_account(db: Session, user: User, password: str | None) -> None:
    _require_password(user, password)
    now = datetime.now(UTC)
    user.account_status = AccountStatus.DELETED
    user.deleted_at = now
    user.username = f"deleted_{user.id.hex}"
    user.email = f"deleted+{user.id.hex}@deleted.invalid"
    user.first_name = "Deleted"
    user.last_name = None
    user.bio = None
    user.password_hash = None
    user.country_code = None
    db.query(SocialProfile).filter(SocialProfile.user_id == user.id).delete()
    db.query(Follow).filter(
        or_(Follow.follower_id == user.id, Follow.following_id == user.id)
    ).delete()
    db.query(UserAvatar).filter(UserAvatar.user_id == user.id).delete()
    db.query(Post).filter(Post.user_id == user.id, Post.deleted_at.is_(None)).update(
        {Post.deleted_at: now}
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Could not delete account, please retry"
        ) from None
