import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import exists, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import (
    REFRESH_TOKEN_EXPIRE_DAYS,
    create_access_token,
    dummy_password_hash,
    hash_password,
    is_opaque_token,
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
DEVICE_FROM_DEVICE = HTTPException(
    status_code=status.HTTP_403_FORBIDDEN,
    detail="Device tokens must be requested from the phone",
)
REVOKED_RETENTION = timedelta(days=30)
SESSION_MAX_AGE = timedelta(days=90)
ALREADY_REGISTERED = HTTPException(
    status_code=status.HTTP_409_CONFLICT,
    detail="Username or email already registered",
)


def _now() -> datetime:
    return datetime.now(UTC)


def session_too_old(auth_time: datetime) -> bool:
    return auth_time <= _now() - SESSION_MAX_AGE


def email_matches(email: str):
    return func.lower(User.email) == email.strip().lower()


def find_login_user(db: Session, identifier: str) -> User | None:
    normalized = identifier.strip().lower()
    by_username = db.query(User).filter(User.username == normalized).first()
    if by_username is not None:
        return by_username
    holders = (
        db.query(User)
        .filter(email_matches(normalized), User.account_status != AccountStatus.DELETED)
        .order_by(User.email_verified.is_(True).desc(), User.created_at)
        .limit(2)
        .all()
    )
    if not holders:
        return None
    if holders[0].email_verified or len(holders) == 1:
        return holders[0]
    return None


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


def lock_user_row(db: Session, user_id) -> bool:
    locked = db.execute(
        select(User.id).where(User.id == user_id).with_for_update(key_share=True)
    ).first()
    return locked is not None


def _add_refresh_token(
    db: Session,
    user_id,
    family_id,
    auth_time: datetime,
    client: str | None,
    parent_family_id=None,
) -> tuple[RefreshToken, str]:
    raw = new_opaque_token()
    row = RefreshToken(
        user_id=user_id,
        family_id=family_id,
        parent_family_id=parent_family_id,
        token_hash=token_digest(raw),
        auth_time=auth_time,
        expires_at=min(
            _now() + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS), auth_time + SESSION_MAX_AGE
        ),
        client=client,
    )
    db.add(row)
    db.flush()
    return row, raw


def _purge_stale(db: Session, user_id) -> None:
    now = _now()
    db.query(RefreshToken).filter(
        RefreshToken.user_id == user_id,
        or_(
            RefreshToken.expires_at < now,
            RefreshToken.revoked_at < now - REVOKED_RETENTION,
        ),
    ).delete(synchronize_session=False)


def _start_family(
    db: Session, user: User, client: str | None, auth_time: datetime | None, parent_family_id=None
) -> dict:
    lock_user_row(db, user.id)
    _purge_stale(db, user.id)
    family_id = uuid.uuid4()
    auth_time = auth_time or _now()
    _, raw = _add_refresh_token(db, user.id, family_id, auth_time, client, parent_family_id)
    return _token_pair(user.id, family_id, auth_time, raw)


def issue_session(
    db: Session, user: User, client: str | None = None, auth_time: datetime | None = None
) -> dict:
    pair = _start_family(db, user, client, auth_time)
    db.commit()
    return pair


def _revoke(db: Session, *conditions) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.revoked_at.is_(None), *conditions)
        .values(revoked_at=_now())
    )


def revoke_family(db: Session, family_id) -> None:
    _revoke(
        db,
        or_(RefreshToken.family_id == family_id, RefreshToken.parent_family_id == family_id),
    )


def revoke_all_families(db: Session, user_id) -> None:
    _revoke(db, RefreshToken.user_id == user_id)


def revoke_other_families(db: Session, user_id, keep_family_id) -> None:
    _revoke(
        db,
        RefreshToken.user_id == user_id,
        RefreshToken.family_id != keep_family_id,
        or_(
            RefreshToken.parent_family_id.is_(None),
            RefreshToken.parent_family_id != keep_family_id,
        ),
    )


def _owner_of(db: Session, raw: str):
    if not is_opaque_token(raw):
        return None
    return db.execute(
        select(RefreshToken.user_id).where(RefreshToken.token_hash == token_digest(raw))
    ).scalar()


def rotate_refresh_token(db: Session, raw: str) -> dict:
    user_id = _owner_of(db, raw)
    if user_id is None or not lock_user_row(db, user_id):
        db.rollback()
        raise INVALID_REFRESH_TOKEN

    row = (
        db.query(RefreshToken)
        .filter(RefreshToken.token_hash == token_digest(raw))
        .populate_existing()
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

    if session_too_old(row.auth_time):
        revoke_family(db, row.family_id)
        db.commit()
        raise INVALID_REFRESH_TOKEN

    user = db.get(User, row.user_id)
    if user is None or user.account_status != AccountStatus.ACTIVE:
        revoke_family(db, row.family_id)
        db.commit()
        raise INVALID_REFRESH_TOKEN

    new_row, new_raw = _add_refresh_token(
        db, row.user_id, row.family_id, row.auth_time, row.client, row.parent_family_id
    )
    row.replaced_by_id = new_row.id
    family_id, auth_time = row.family_id, row.auth_time
    _purge_stale(db, user.id)
    db.commit()
    return _token_pair(user.id, family_id, auth_time, new_raw)


def logout(db: Session, raw: str) -> None:
    user_id = _owner_of(db, raw)
    if user_id is not None and lock_user_row(db, user_id):
        family_id = db.execute(
            select(RefreshToken.family_id).where(RefreshToken.token_hash == token_digest(raw))
        ).scalar()
        if family_id is not None:
            revoke_family(db, family_id)
    db.commit()


def logout_all(db: Session, user: User) -> None:
    lock_user_row(db, user.id)
    revoke_all_families(db, user.id)
    db.commit()


def _is_device_family(db: Session, family_id) -> bool:
    return (
        db.execute(
            select(RefreshToken.id).where(
                RefreshToken.family_id == family_id,
                RefreshToken.parent_family_id.is_not(None),
            )
        ).first()
        is not None
    )


WATCH_CLIENT = "watch"


def is_watch_family(db: Session, family_id) -> bool:
    return (
        db.execute(
            select(RefreshToken.id).where(
                RefreshToken.family_id == family_id,
                RefreshToken.client == WATCH_CLIENT,
                RefreshToken.parent_family_id.is_not(None),
            )
        ).first()
        is not None
    )


def issue_device_session(
    db: Session, user: User, client: str, auth_time: int, parent_family_id
) -> dict:
    lock_user_row(db, user.id)
    if _is_device_family(db, parent_family_id):
        db.rollback()
        raise DEVICE_FROM_DEVICE
    if session_too_old(datetime.fromtimestamp(auth_time, UTC)):
        db.rollback()
        raise INVALID_REFRESH_TOKEN
    _revoke(
        db,
        RefreshToken.user_id == user.id,
        RefreshToken.parent_family_id == parent_family_id,
    )
    pair = _start_family(
        db, user, client, datetime.fromtimestamp(auth_time, UTC), parent_family_id
    )
    db.commit()
    return pair


def active_session_clause(user_id_column, family_id):
    return exists().where(
        RefreshToken.user_id == user_id_column,
        RefreshToken.family_id == family_id,
        RefreshToken.revoked_at.is_(None),
    )


def register(db: Session, request: UserRegister) -> User:
    existing = (
        db.query(User.id)
        .filter(
            (User.username == request.username)
            | (
                email_matches(request.email)
                & User.email_verified.is_(True)
                & (User.account_status != AccountStatus.DELETED)
            )
        )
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
