import hashlib
import hmac
import time
from datetime import UTC, datetime
from functools import cache

import httpx
import jwt
from fastapi import HTTPException, status
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.configs.config import settings
from app.configs.logger_config import logger
from app.core.observability import observability
from app.core.security import token_digest
from app.models.auth_tokens import AppleIdentityToken
from app.models.users import AccountStatus, User
from app.schemas.auth import AppleSignInRequest
from app.services.auth import INACTIVE_ACCOUNT, email_matches, issue_session
from app.services.users import allocate_username, release_unverified_email

APPLE_ISSUER = "https://appleid.apple.com"
APPLE_KEYS_URL = f"{APPLE_ISSUER}/auth/keys"
APPLE_TOKEN_URL = f"{APPLE_ISSUER}/auth/token"
APPLE_REVOKE_URL = f"{APPLE_ISSUER}/auth/revoke"
JWKS_LIFESPAN_SECONDS = 3600
CLIENT_SECRET_TTL_SECONDS = 300
APPLE_HTTP_TIMEOUT = 10.0

INVALID_APPLE_TOKEN = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid Apple credential")
APPLE_UNAVAILABLE = HTTPException(
    status.HTTP_503_SERVICE_UNAVAILABLE, "Apple sign-in is unavailable, please retry"
)
NO_EMAIL = HTTPException(status.HTTP_400_BAD_REQUEST, "Apple did not share a verified email")
EMAIL_EXISTS = HTTPException(
    status.HTTP_409_CONFLICT, "An account with this email exists. Log in with your password."
)


@cache
def _jwks_client() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(
        APPLE_KEYS_URL,
        cache_jwk_set=True,
        lifespan=JWKS_LIFESPAN_SECONDS,
        timeout=int(APPLE_HTTP_TIMEOUT),
    )


def _signing_key(identity_token: str):
    try:
        return _jwks_client().get_signing_key_from_jwt(identity_token).key
    except jwt.PyJWKClientConnectionError:
        logger.warning("Apple JWKS fetch failed")
        raise APPLE_UNAVAILABLE from None
    except (jwt.PyJWKClientError, jwt.DecodeError):
        raise INVALID_APPLE_TOKEN from None


def nonce_digest(raw_nonce: str) -> str:
    return hashlib.sha256(raw_nonce.encode()).hexdigest()


def verify_identity_token(identity_token: str, raw_nonce: str) -> dict:
    if not settings.APPLE_CLIENT_IDS:
        raise APPLE_UNAVAILABLE
    key = _signing_key(identity_token)
    try:
        claims = jwt.decode(
            identity_token,
            key,
            algorithms=["RS256"],
            audience=settings.APPLE_CLIENT_IDS,
            issuer=APPLE_ISSUER,
            options={"require": ["iss", "aud", "exp", "iat", "sub", "nonce"]},
        )
    except jwt.InvalidTokenError:
        raise INVALID_APPLE_TOKEN from None
    if not hmac.compare_digest(str(claims["nonce"]), nonce_digest(raw_nonce)):
        raise INVALID_APPLE_TOKEN
    if not isinstance(claims["sub"], str) or not claims["sub"]:
        raise INVALID_APPLE_TOKEN
    return claims


def _verified_email(claims: dict) -> str | None:
    email = claims.get("email")
    if not isinstance(email, str) or not email.strip():
        return None
    if claims.get("email_verified") not in (True, "true"):
        return None
    return email.strip().lower()


def _clean_name(value: str | None) -> str:
    return (value or "").strip()


def _find_by_sub(db: Session, apple_sub: str) -> User | None:
    return db.query(User).filter(User.apple_sub == apple_sub).first()


def _active(user: User) -> User:
    if user.account_status != AccountStatus.ACTIVE:
        raise INACTIVE_ACCOUNT
    return user


def _link_existing(db: Session, email: str, apple_sub: str) -> User | None:
    user = (
        db.query(User)
        .filter(
            email_matches(email),
            User.account_status != AccountStatus.DELETED,
            User.email_verified.is_(True),
        )
        .with_for_update()
        .first()
    )
    if user is None:
        release_unverified_email(db, email)
        return None
    if user.apple_sub is not None:
        db.rollback()
        raise EMAIL_EXISTS
    if user.account_status != AccountStatus.ACTIVE:
        db.rollback()
        raise INACTIVE_ACCOUNT
    user.apple_sub = apple_sub
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise EMAIL_EXISTS from None
    db.refresh(user)
    return user


def resolve_apple_user(
    db: Session, claims: dict, first_name: str | None, last_name: str | None
) -> User:
    apple_sub = claims["sub"]
    user = _find_by_sub(db, apple_sub)
    if user is not None:
        return _active(user)

    email = _verified_email(claims)
    if email is None:
        raise NO_EMAIL

    linked = _link_existing(db, email, apple_sub)
    if linked is not None:
        return linked

    first = _clean_name(first_name) or "User"
    last = _clean_name(last_name)
    user = User(
        first_name=first,
        last_name=last,
        username=allocate_username(db, first, last),
        email=email,
        email_verified=True,
        apple_sub=apple_sub,
    )
    try:
        db.add(user)
        db.commit()
        observability.capture("user_signed_up", str(user.id), {"method": "apple"})
    except IntegrityError:
        db.rollback()
        user = _find_by_sub(db, apple_sub)
        if user is None:
            raise EMAIL_EXISTS from None
        _active(user)
    db.refresh(user)
    return user


def revocation_client_id() -> str:
    return settings.APPLE_CLIENT_IDS[0]


def client_secret(client_id: str) -> str:
    now = int(time.time())
    return jwt.encode(
        {
            "iss": settings.APPLE_TEAM_ID,
            "iat": now,
            "exp": now + CLIENT_SECRET_TTL_SECONDS,
            "aud": APPLE_ISSUER,
            "sub": client_id,
        },
        settings.APPLE_PRIVATE_KEY.get_secret_value().replace("\\n", "\n"),
        algorithm="ES256",
        headers={"kid": settings.APPLE_KEY_ID},
    )


def _post_apple(url: str, data: dict) -> httpx.Response:
    client_id = revocation_client_id()
    return httpx.post(
        url,
        data={"client_id": client_id, "client_secret": client_secret(client_id), **data},
        timeout=APPLE_HTTP_TIMEOUT,
    )


def fetch_refresh_token(authorization_code: str) -> str | None:
    try:
        response = _post_apple(
            APPLE_TOKEN_URL,
            {"code": authorization_code, "grant_type": "authorization_code"},
        )
    except Exception:
        logger.warning("Apple authorization code exchange failed")
        return None
    if response.status_code != status.HTTP_200_OK:
        logger.warning("Apple authorization code exchange rejected: %s", response.status_code)
        return None
    token = response.json().get("refresh_token")
    return token if isinstance(token, str) and token else None


def revoke_refresh_token(refresh_token: str) -> bool:
    if not settings.apple_revocation_enabled or not settings.APPLE_CLIENT_IDS:
        return False
    try:
        response = _post_apple(
            APPLE_REVOKE_URL,
            {"token": refresh_token, "token_type_hint": "refresh_token"},
        )
    except Exception:
        logger.warning("Apple token revocation failed")
        return False
    if response.status_code != status.HTTP_200_OK:
        logger.warning("Apple token revocation rejected: %s", response.status_code)
        return False
    return True


def _store_refresh_token(db: Session, user: User, claims: dict, code: str | None) -> None:
    if code is None or user.apple_refresh_token is not None:
        return
    if not settings.apple_revocation_enabled or claims["aud"] != revocation_client_id():
        return
    token = fetch_refresh_token(code)
    if token is None:
        return
    user.apple_refresh_token = token
    db.commit()


def consume_identity_token(db: Session, identity_token: str, claims: dict) -> None:
    now = datetime.now(UTC)
    db.query(AppleIdentityToken).filter(AppleIdentityToken.expires_at < now).delete(
        synchronize_session=False
    )
    recorded = db.execute(
        insert(AppleIdentityToken)
        .values(
            token_hash=token_digest(identity_token),
            expires_at=datetime.fromtimestamp(int(claims["exp"]), UTC),
        )
        .on_conflict_do_nothing()
        .returning(AppleIdentityToken.token_hash)
    ).scalar()
    db.commit()
    if recorded is None:
        raise INVALID_APPLE_TOKEN


def sign_in_with_apple(db: Session, body: AppleSignInRequest) -> dict:
    claims = verify_identity_token(body.identity_token, body.nonce)
    consume_identity_token(db, body.identity_token, claims)
    user = resolve_apple_user(db, claims, body.first_name, body.last_name)
    _store_refresh_token(db, user, claims, body.authorization_code)
    return issue_session(db, user, client="mobile")
