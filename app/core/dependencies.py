from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.database import get_db
from app.models.users import AccountStatus, AccountType, User
from app.schemas.auth import TokenData
from app.services.auth import active_session_clause, is_watch_family

bearer_scheme = HTTPBearer(auto_error=False)

CREDENTIALS_ERROR = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials",
    headers={"WWW-Authenticate": "Bearer"},
)


def _token_data(credentials: HTTPAuthorizationCredentials | None) -> TokenData | None:
    if credentials is None:
        return None
    payload = decode_access_token(credentials.credentials)
    if not payload:
        return None
    try:
        return TokenData(**payload)
    except (ValidationError, TypeError):
        return None


def get_current_user_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> TokenData:
    token_data = _token_data(credentials)
    if token_data is None:
        raise CREDENTIALS_ERROR
    return token_data


def _session_user(db: Session, token_data: TokenData) -> User | None:
    return (
        db.query(User)
        .filter(User.id == token_data.sub, active_session_clause(User.id, token_data.sid))
        .first()
    )


def get_current_user(
    token_data: TokenData = Depends(get_current_user_token),
    db: Session = Depends(get_db),
) -> User:
    user = _session_user(db, token_data)
    if user is None:
        raise CREDENTIALS_ERROR
    if user.account_status != AccountStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is not active",
        )
    return user


def is_watch_request(
    token_data: TokenData = Depends(get_current_user_token),
    db: Session = Depends(get_db),
) -> bool:
    return is_watch_family(db, token_data.sid)


def get_optional_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    token_data = _token_data(credentials)
    if token_data is None:
        return None
    user = _session_user(db, token_data)
    if user is None or user.account_status != AccountStatus.ACTIVE:
        return None
    return user


def get_admin_user(user: User = Depends(get_current_user)) -> User:
    if user.account_type != AccountType.ADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
    return user
