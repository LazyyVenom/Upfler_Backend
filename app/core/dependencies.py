from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import ACCESS_TOKEN_TYPE, decode_token
from app.db.database import get_db
from app.models.users import AccountStatus, User
from app.schemas.auth import TokenData

bearer_scheme = HTTPBearer(auto_error=False)

CREDENTIALS_ERROR = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials",
    headers={"WWW-Authenticate": "Bearer"},
)


def _token_data(credentials: HTTPAuthorizationCredentials | None) -> TokenData | None:
    if credentials is None:
        return None
    payload = decode_token(credentials.credentials, ACCESS_TOKEN_TYPE)
    if not payload:
        return None
    try:
        return TokenData(**payload)
    except ValueError:
        return None


def get_current_user_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> TokenData:
    token_data = _token_data(credentials)
    if token_data is None:
        raise CREDENTIALS_ERROR
    return token_data


def get_current_user(
    token_data: TokenData = Depends(get_current_user_token),
    db: Session = Depends(get_db),
) -> User:
    user = db.query(User).filter(User.id == token_data.id).first()
    if not user or user.token_version != token_data.ver:
        raise CREDENTIALS_ERROR
    if user.account_status != AccountStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is not active",
        )
    return user


def get_optional_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    token_data = _token_data(credentials)
    if token_data is None:
        return None
    return (
        db.query(User)
        .filter(
            User.id == token_data.id,
            User.token_version == token_data.ver,
            User.account_status == AccountStatus.ACTIVE,
        )
        .first()
    )
