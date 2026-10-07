import secrets

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Query, Session

from app.models.avatars import UserAvatar
from app.models.social_profiles import SocialProfile
from app.models.users import AccountStatus, User
from app.schemas.users import UserPatch
from app.utils.username import (
    USERNAME_MIN_LENGTH,
    generate_username,
    random_username,
)


def serialize_user(db: Session, user: User) -> dict:
    avatar_url = user.user_avatar.svg_data if (user.user_avatar and user.user_avatar.svg_data) else ""

    profiles = (
        db.query(SocialProfile)
        .filter(SocialProfile.user_id == user.id)
        .order_by(SocialProfile.platform)
        .all()
    )

    return {
        "email": user.email,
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


def get_user_by_username(db: Session, username: str) -> User:
    user = (
        db.query(User)
        .filter(
            User.username == username,
            User.account_status == AccountStatus.ACTIVE,
            User.deleted_at.is_(None),
        )
        .first()
    )
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    return user


def update_user(db: Session, user: User, request: UserPatch) -> User:
    updates = request.model_dump(exclude_unset=True)

    username = updates.get("username")
    if username and username != user.username:
        if db.query(User.id).filter(User.username == username).first():
            raise HTTPException(status.HTTP_409_CONFLICT, "Username already exists")

    email = updates.get("email")
    if email and email != user.email:
        if db.query(User.id).filter(User.email == email).first():
            raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
        updates["email_verified"] = False

    for field, value in updates.items():
        setattr(user, field, value)

    db.commit()
    db.refresh(user)
    return user


def search_users(db: Session, query: str | None) -> Query:
    users = (
        db.query(
            User.username,
            User.first_name,
            User.last_name,
            func.coalesce(UserAvatar.svg_data, "").label("avatar_url"),
        )
        .outerjoin(UserAvatar, User.id == UserAvatar.user_id)
        .filter(
            User.account_status == AccountStatus.ACTIVE,
            User.deleted_at.is_(None),
        )
    )

    if query:
        escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        users = users.filter(User.username.ilike(f"{escaped}%", escape="\\"))

    return users.order_by(User.username)


def username_exists(db: Session, username: str) -> bool:
    return db.query(User.id).filter(User.username == username).first() is not None


def allocate_username(db: Session, first_name: str, last_name: str) -> str:
    for _ in range(5):
        candidate = generate_username(first_name, last_name)
        if len(candidate) >= USERNAME_MIN_LENGTH and not username_exists(db, candidate):
            return candidate

    for _ in range(5):
        candidate = random_username()
        if not username_exists(db, candidate):
            return candidate

    return f"u{secrets.token_hex(8)}"
