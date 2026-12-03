import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import (
    REFRESH_TOKEN_EXPIRE_DAYS,
    create_access_token,
    dummy_password_hash,
    hash_password,
    new_opaque_token,
    token_digest,
)
from app.models.auth_tokens import RefreshToken
from app.models.users import AccountStatus, User
from app.schemas.auth import UserRegister

INVALID_CREDENTIALS = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials"
)
INVALID_REFRESH_TOKEN = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token"
)
INACTIVE_ACCOUNT = HTTPException(
    status_code=status.HTTP_403_FORBIDDEN, detail="Account is not active"
)
ALREADY_REGISTERED = HTTPException(
    status_code=status.HTTP_409_CONFLICT,
    detail="Username or email already registered",
)


def _now() -> datetime:
    return datetime.now(UTC)


def email_matches(email: str):
    return func.lower(User.email) == email.strip().lower()


def find_login_user(db: Session, identifier: str) -> User | None:
    normalized = identifier.strip().lower()
    return (
        db.query(User)
        .filter((User.username == normalized) | email_matches(normalized))
        .order_by(User.created_at)
        .first()
    )


def login_hash_for(user: User | None) -> str:
    if user is None or not user.password_hash:
        return dummy_password_hash()
    return user.password_hash


def check_login(user: User | None, password_ok: bool) -> User:
    if user is None or not user.password_hash or not password_ok:
        raise INVALID_CREDENTIALS
    if user.account_status != AccountStatus.ACTIVE:
        raise INACTIVE_ACCOUNT
    return user


def _token_pair(user_id, family_id, auth_time: datetime, refresh_token: str) -> dict:
    return {
        "access_token": create_access_token(
            str(user_id), str(family_id), int(auth_time.timestamp())
        ),
        "refresh_token": refresh_token,
        "token_type": "bearer",
    }


def _add_refresh_token(
    db: Session, user_id, family_id, auth_time: datetime, client: str | None
) -> tuple[RefreshToken, str]:
    raw = new_opaque_token()
    row = RefreshToken(
        user_id=user_id,
        family_id=family_id,
        token_hash=token_digest(raw),
        auth_time=auth_time,
        expires_at=_now() + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
        client=client,
    )
    db.add(row)
    db.flush()
    return row, raw


def _purge_expired(db: Session, user_id) -> None:
    db.query(RefreshToken).filter(
        RefreshToken.user_id == user_id, RefreshToken.expires_at < _now()
    ).delete(synchronize_session=False)


def issue_session(
    db: Session, user: User, client: str | None = None, auth_time: datetime | None = None
) -> dict:
    _purge_expired(db, user.id)
    family_id = uuid.uuid4()
    auth_time = auth_time or _now()
    _, raw = _add_refresh_token(db, user.id, family_id, auth_time, client)
    db.commit()
    return _token_pair(user.id, family_id, auth_time, raw)


def _revoke(db: Session, *conditions) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.revoked_at.is_(None), *conditions)
        .values(revoked_at=_now())
    )


def revoke_family(db: Session, family_id) -> None:
    _revoke(db, RefreshToken.family_id == family_id)


def revoke_all_families(db: Session, user_id) -> None:
    _revoke(db, RefreshToken.user_id == user_id)


def revoke_other_families(db: Session, user_id, keep_family_id) -> None:
    _revoke(db, RefreshToken.user_id == user_id, RefreshToken.family_id != keep_family_id)


def rotate_refresh_token(db: Session, raw: str) -> dict:
    row = (
        db.query(RefreshToken)
        .filter(RefreshToken.token_hash == token_digest(raw))
        .with_for_update()
        .first()
    )
    if row is None:
        db.rollback()
        raise INVALID_REFRESH_TOKEN

    if row.revoked_at is not None or row.replaced_by_id is not None:
        revoke_family(db, row.family_id)
        db.commit()
        raise INVALID_REFRESH_TOKEN

    if row.expires_at <= _now():
        db.rollback()
        raise INVALID_REFRESH_TOKEN

    user = db.get(User, row.user_id)
    if user is None or user.account_status != AccountStatus.ACTIVE:
        revoke_family(db, row.family_id)
        db.commit()
        raise INVALID_REFRESH_TOKEN

    new_row, new_raw = _add_refresh_token(
        db, row.user_id, row.family_id, row.auth_time, row.client
    )
    row.replaced_by_id = new_row.id
    family_id, auth_time = row.family_id, row.auth_time
    db.commit()
    return _token_pair(user.id, family_id, auth_time, new_raw)


def logout(db: Session, raw: str) -> None:
    family_id = (
        db.query(RefreshToken.family_id)
        .filter(RefreshToken.token_hash == token_digest(raw))
        .scalar()
    )
    if family_id is not None:
        revoke_family(db, family_id)
    db.commit()


def logout_all(db: Session, user: User) -> None:
    revoke_all_families(db, user.id)
    db.commit()


def issue_device_session(db: Session, user: User, client: str, auth_time: int) -> dict:
    return issue_session(db, user, client=client, auth_time=datetime.fromtimestamp(auth_time, UTC))


def family_is_active(db: Session, user_id, family_id) -> bool:
    return (
        db.query(RefreshToken.id)
        .filter(
            RefreshToken.user_id == user_id,
            RefreshToken.family_id == family_id,
            RefreshToken.revoked_at.is_(None),
        )
        .first()
        is not None
    )


def register(db: Session, request: UserRegister) -> User:
    existing = (
        db.query(User.id)
        .filter((User.username == request.username) | email_matches(request.email))
        .first()
    )
    if existing:
        raise ALREADY_REGISTERED

    user = User(
        email=request.email,
        username=request.username,
        first_name=request.first_name,
        last_name=request.last_name,
        password_hash=hash_password(request.password),
    )

    try:
        db.add(user)
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise ALREADY_REGISTERED from None

    return user
