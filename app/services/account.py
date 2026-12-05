from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.observability import observability
from app.core.security import hash_password, verify_password
from app.models.avatars import UserAvatar
from app.models.follows import Follow
from app.models.posts import Post
from app.models.social_profiles import SocialProfile
from app.models.users import AccountStatus, User
from app.schemas.account import SocialProfileItem, SocialProfileResponse
from app.services.apple_auth import revoke_refresh_token
from app.services.auth import revoke_all_families, revoke_other_families

REAUTH_WINDOW = timedelta(minutes=10)

CONFIRM_PASSWORD = HTTPException(status.HTTP_403_FORBIDDEN, "Please confirm your password")
SIGN_IN_AGAIN = HTTPException(status.HTTP_403_FORBIDDEN, "Please sign in again")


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


def require_reauth(user: User, current_password: str | None, auth_time: int) -> None:
    if user.password_hash:
        if not current_password or not verify_password(current_password, user.password_hash):
            raise CONFIRM_PASSWORD
        return
    if datetime.now(UTC) - datetime.fromtimestamp(auth_time, UTC) > REAUTH_WINDOW:
        raise SIGN_IN_AGAIN


def change_password(
    db: Session, user: User, current: str | None, new: str, auth_time: int, family_id
) -> None:
    _lock_user(db, user)
    require_reauth(user, current, auth_time)
    user.password_hash = hash_password(new)
    revoke_other_families(db, user.id, family_id)
    db.commit()


def delete_account(db: Session, user: User, password: str | None, auth_time: int) -> None:
    _lock_user(db, user)
    require_reauth(user, password, auth_time)
    now = datetime.now(UTC)
    apple_refresh_token = user.apple_refresh_token
    user.account_status = AccountStatus.DELETED
    user.deleted_at = now
    user.username = f"deleted_{user.id.hex}"
    user.email = f"deleted+{user.id.hex}@deleted.invalid"
    user.first_name = "Deleted"
    user.last_name = None
    user.bio = None
    user.password_hash = None
    user.google_sub = None
    user.apple_sub = None
    user.apple_refresh_token = None
    user.country_code = None
    revoke_all_families(db, user.id)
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
    observability.capture("account_deleted", str(user.id))
    if apple_refresh_token:
        revoke_refresh_token(apple_refresh_token)
