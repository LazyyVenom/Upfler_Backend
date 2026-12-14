import secrets
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import exists, func, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Query, Session

from app.models.avatars import UserAvatar
from app.models.follows import Follow
from app.models.social_profiles import SocialProfile
from app.models.users import AccountStatus, User
from app.schemas.users import UserPatch
from app.services.blocks import not_blocked_clause
from app.services.visibility import active_user_clause
from app.utils.username import (
    USERNAME_MIN_LENGTH,
    generate_username,
    is_reserved_username,
    random_username,
)


def serialize_user(db: Session, user: User) -> dict:
    avatar = user.user_avatar
    avatar_url = avatar.svg_data if avatar and avatar.svg_data else None

    profiles = (
        db.query(SocialProfile)
        .filter(SocialProfile.user_id == user.id)
        .order_by(SocialProfile.platform)
        .all()
    )

    return {
        "email": user.email or "",
        "username": user.username,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "bio": user.bio,
        "avatar_url": avatar_url,
        "country_code": user.country_code,
        "xp_points": user.xp_points,
        "accent_color": user.accent_color,
        "theme": user.theme,
        "timezone": user.timezone,
        "has_password": user.password_hash is not None,
        "social_profiles": [
            {"id": row.id, "platform": row.platform, "url": row.url} for row in profiles
        ],
    }


def get_user_by_username(db: Session, username: str, viewer: User | None = None) -> User:
    user = (
        db.query(User)
        .filter(
            User.username == username,
            active_user_clause(),
            not_blocked_clause(viewer.id if viewer else None, User.id),
        )
        .first()
    )
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    return user


def changes_email(user: User, request: UserPatch) -> bool:
    return request.email is not None and request.email != (user.email or "").lower()


def update_user(db: Session, user: User, request: UserPatch) -> User:
    updates = request.model_dump(exclude_unset=True, exclude={"current_password"})

    username = updates.get("username")
    if username and username != user.username and username_exists(db, username):
        raise HTTPException(status.HTTP_409_CONFLICT, "Username already exists")

    email = updates.get("email")
    if email and email != (user.email or "").lower():
        if verified_email_exists(db, email, exclude_id=user.id):
            raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
        updates["email_verified"] = False

    for field, value in updates.items():
        setattr(user, field, value)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Username or email already registered"
        ) from None
    db.refresh(user)
    return user


def search_users(db: Session, query: str | None, viewer_id: UUID) -> Query:
    users = (
        db.query(
            User.username,
            User.first_name,
            User.last_name,
            UserAvatar.svg_data.label("avatar_url"),
            exists()
            .where(Follow.follower_id == viewer_id, Follow.following_id == User.id)
            .label("is_following"),
        )
        .outerjoin(UserAvatar, User.id == UserAvatar.user_id)
        .filter(
            active_user_clause(),
            not_blocked_clause(viewer_id, User.id),
            User.id != viewer_id,
        )
    )

    if query:
        escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        users = users.filter(User.username.ilike(f"{escaped}%", escape="\\"))

    return users.order_by(User.username)


def username_exists(db: Session, username: str) -> bool:
    return db.query(User.id).filter(User.username == username).first() is not None


def verified_email_exists(db: Session, email: str, exclude_id=None) -> bool:
    query = db.query(User.id).filter(
        func.lower(User.email) == email.lower(),
        User.account_status != AccountStatus.DELETED,
        User.email_verified.is_(True),
    )
    if exclude_id is not None:
        query = query.filter(User.id != exclude_id)
    return query.first() is not None


def release_unverified_email(db: Session, email: str) -> None:
    db.execute(
        update(User)
        .where(
            func.lower(User.email) == email.strip().lower(),
            User.email_verified.isnot(True),
        )
        .values(email=None)
    )


def is_username_available(db: Session, candidate: str) -> bool:
    return not is_reserved_username(candidate) and not username_exists(db, candidate)


def allocate_username(db: Session, first_name: str, last_name: str) -> str:
    for _ in range(5):
        candidate = generate_username(first_name, last_name)
        if len(candidate) >= USERNAME_MIN_LENGTH and is_username_available(db, candidate):
            return candidate

    for _ in range(5):
        candidate = random_username()
        if is_username_available(db, candidate):
            return candidate

    return f"u{secrets.token_hex(8)}"
