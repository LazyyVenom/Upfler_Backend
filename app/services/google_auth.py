from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.observability import observability
from app.core.security import is_opaque_token, new_opaque_token, pkce_matches, token_digest
from app.models.auth_tokens import GoogleAuthCode
from app.models.users import AccountStatus, User
from app.services.auth import INACTIVE_ACCOUNT, issue_session
from app.services.users import (
    allocate_username,
    is_username_available,
    release_unverified_email,
    verified_email_exists,
)

GOOGLE_CODE_TTL = timedelta(seconds=60)
GOOGLE_CODE_RETENTION = timedelta(days=1)

INVALID_CODE = HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired code")
EMAIL_EXISTS = HTTPException(
    status.HTTP_409_CONFLICT, "An account with this email exists. Log in with your password."
)


def _now() -> datetime:
    return datetime.now(UTC)


def create_google_code(db: Session, user_info: dict, platform: str, code_challenge: str) -> str:
    now = _now()
    db.query(GoogleAuthCode).filter(
        GoogleAuthCode.expires_at < now - GOOGLE_CODE_RETENTION
    ).delete(synchronize_session=False)
    raw = new_opaque_token()
    db.add(
        GoogleAuthCode(
            code_hash=token_digest(raw),
            code_challenge=code_challenge,
            platform=platform,
            google_sub=str(user_info["sub"]),
            email=user_info["email"].strip().lower(),
            given_name=user_info.get("given_name"),
            family_name=user_info.get("family_name"),
            expires_at=now + GOOGLE_CODE_TTL,
        )
    )
    db.commit()
    return raw


def _consume_code(db: Session, raw: str, verifier: str) -> GoogleAuthCode:
    if not is_opaque_token(raw):
        raise INVALID_CODE
    row = (
        db.query(GoogleAuthCode)
        .filter(GoogleAuthCode.code_hash == token_digest(raw))
        .with_for_update()
        .first()
    )
    now = _now()
    if row is None or row.used_at is not None or row.expires_at <= now:
        db.rollback()
        raise INVALID_CODE
    row.used_at = now
    db.commit()
    if not pkce_matches(verifier, row.code_challenge):
        raise INVALID_CODE
    return row


def _find_by_sub(db: Session, google_sub: str) -> User | None:
    return db.query(User).filter(User.google_sub == google_sub).first()


def resolve_google_user(
    db: Session, code: GoogleAuthCode, username: str | None = None
) -> User:
    user = _find_by_sub(db, code.google_sub)
    if user is not None:
        if user.account_status != AccountStatus.ACTIVE:
            raise INACTIVE_ACCOUNT
        return user

    if verified_email_exists(db, code.email):
        raise EMAIL_EXISTS
    release_unverified_email(db, code.email)

    first_name = code.given_name or "User"
    last_name = code.family_name or ""
    requested = username if username and is_username_available(db, username) else None
    user = User(
        first_name=first_name,
        last_name=last_name,
        username=requested or allocate_username(db, first_name, last_name),
        email=code.email,
        email_verified=True,
        google_sub=code.google_sub,
    )
    try:
        db.add(user)
        db.commit()
        observability.capture("user_signed_up", str(user.id), {"method": "google"})
    except IntegrityError:
        db.rollback()
        user = _find_by_sub(db, code.google_sub)
        if user is not None:
            if user.account_status != AccountStatus.ACTIVE:
                raise INACTIVE_ACCOUNT from None
            db.refresh(user)
            return user
        if verified_email_exists(db, code.email) or requested is None:
            raise EMAIL_EXISTS from None
        release_unverified_email(db, code.email)
        user = User(
            first_name=first_name,
            last_name=last_name,
            username=allocate_username(db, first_name, last_name),
            email=code.email,
            email_verified=True,
            google_sub=code.google_sub,
        )
        try:
            db.add(user)
            db.commit()
            observability.capture("user_signed_up", str(user.id), {"method": "google"})
        except IntegrityError:
            db.rollback()
            raise EMAIL_EXISTS from None
    db.refresh(user)
    return user


def exchange_google_code(
    db: Session, raw: str, verifier: str, username: str | None = None
) -> dict:
    code = _consume_code(db, raw, verifier)
    user = resolve_google_user(db, code, username=username)
    return issue_session(db, user, client=code.platform)
