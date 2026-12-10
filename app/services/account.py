from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import and_, delete, exists, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.observability import observability
from app.core.observability.person_deletion import delete_person
from app.core.security import hash_password, verify_password
from app.models.auth_tokens import GoogleAuthCode
from app.models.bookmarks import Bookmark, BookmarkTarget
from app.models.comments import PostComment
from app.models.habits.habit_loggings import HabitLogging
from app.models.habits.habit_templates import HabitTemplate
from app.models.habits.user_habits import UserHabit
from app.models.moderation import Report, ReportTargetType
from app.models.posts import Post
from app.models.social_profiles import SocialProfile
from app.models.users import User
from app.schemas.account import SocialProfileItem, SocialProfileResponse
from app.services.apple_auth import revoke_refresh_token
from app.services.auth import revoke_other_families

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


def _private_template_ids(db: Session, user_id) -> list:
    used_by_others = or_(
        exists().where(UserHabit.template_id == HabitTemplate.id, UserHabit.user_id != user_id),
        exists().where(
            HabitLogging.template_id == HabitTemplate.id, HabitLogging.user_id != user_id
        ),
        exists().where(
            Bookmark.target_type == BookmarkTarget.HABIT_TEMPLATE.value,
            Bookmark.target_id == HabitTemplate.id,
            Bookmark.user_id != user_id,
        ),
    )
    rows = db.query(HabitTemplate.id).filter(
        HabitTemplate.creator_id == user_id,
        HabitTemplate.is_approved.isnot(True),
        ~used_by_others,
    )
    return [row.id for row in rows]


def _purge_user(db: Session, user: User) -> None:
    post_ids = select(Post.id).where(Post.user_id == user.id).scalar_subquery()
    comment_ids = (
        select(PostComment.id)
        .where(or_(PostComment.user_id == user.id, PostComment.post_id.in_(post_ids)))
        .scalar_subquery()
    )
    db.query(Report).filter(
        or_(
            and_(Report.target_type == ReportTargetType.USER, Report.target_id == user.id),
            and_(Report.target_type == ReportTargetType.POST, Report.target_id.in_(post_ids)),
            and_(
                Report.target_type == ReportTargetType.COMMENT,
                Report.target_id.in_(comment_ids),
            ),
        )
    ).delete(synchronize_session=False)
    db.query(Bookmark).filter(
        Bookmark.target_type == BookmarkTarget.POST.value, Bookmark.target_id.in_(post_ids)
    ).delete(synchronize_session=False)
    if user.google_sub:
        db.query(GoogleAuthCode).filter(GoogleAuthCode.google_sub == user.google_sub).delete(
            synchronize_session=False
        )
    template_ids = _private_template_ids(db, user.id)
    db.execute(delete(User).where(User.id == user.id))
    if template_ids:
        db.execute(delete(HabitTemplate).where(HabitTemplate.id.in_(template_ids)))


def delete_account(db: Session, user: User, password: str | None, auth_time: int) -> None:
    _lock_user(db, user)
    require_reauth(user, password, auth_time)
    user_id = str(user.id)
    apple_refresh_token = user.apple_refresh_token
    try:
        _purge_user(db, user)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Could not delete account, please retry"
        ) from None
    db.expunge_all()
    if apple_refresh_token:
        revoke_refresh_token(apple_refresh_token)
    observability.capture("account_deleted", user_id, {"$process_person_profile": False})
    delete_person(user_id)
