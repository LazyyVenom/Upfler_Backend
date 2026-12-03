import base64
import hashlib
import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta
from functools import cache

import anyio
import bcrypt
import jwt

from app.configs.config import settings

SECRET_KEY = settings.SECRET_KEY.get_secret_value()
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 15
REFRESH_TOKEN_EXPIRE_DAYS = 30
REQUIRED_ACCESS_CLAIMS = ["sub", "sid", "exp", "iat", "auth_time"]
BCRYPT_CONCURRENCY = 4
OPAQUE_TOKEN = re.compile(r"[A-Za-z0-9_-]{1,256}")


def _password_bytes(password: str) -> bytes:
    return password.encode("utf-8", "surrogatepass")[:72]


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_password_bytes(password), bcrypt.gensalt()).decode()


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(_password_bytes(plain), hashed.encode())
    except ValueError:
        return False


@cache
def dummy_password_hash() -> str:
    return hash_password(secrets.token_urlsafe(16))


@cache
def _bcrypt_limiter() -> anyio.CapacityLimiter:
    return anyio.CapacityLimiter(BCRYPT_CONCURRENCY)


async def run_bcrypt(func, *args):
    return await anyio.to_thread.run_sync(func, *args, limiter=_bcrypt_limiter())


def create_access_token(
    user_id: str,
    family_id: str,
    auth_time: int,
    expires_delta: timedelta = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "sid": str(family_id),
        "auth_time": int(auth_time),
        "iat": now,
        "exp": now + expires_delta,
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict | None:
    try:
        return jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM],
            options={"require": REQUIRED_ACCESS_CLAIMS},
        )
    except jwt.PyJWTError:
        return None


def new_opaque_token() -> str:
    return secrets.token_urlsafe(32)


def is_opaque_token(value: str) -> bool:
    return OPAQUE_TOKEN.fullmatch(value) is not None


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8", "surrogatepass")).hexdigest()


def pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def pkce_matches(verifier: str, challenge: str) -> bool:
    return hmac.compare_digest(pkce_challenge(verifier), challenge)
