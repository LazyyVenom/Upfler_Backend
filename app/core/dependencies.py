
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.security import ACCESS_TOKEN_TYPE, decode_token
from app.db.database import get_db
from app.models.users import AccountStatus, User
from app.schemas.auth import TokenData

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")
oauth2_scheme_optional = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)

CREDENTIALS_ERROR = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials",
    headers={"WWW-Authenticate": "Bearer"},
)


def get_current_user_token(token: str = Depends(oauth2_scheme)) -> TokenData:
    payload = decode_token(token, ACCESS_TOKEN_TYPE)
    if not payload:
        raise CREDENTIALS_ERROR
    try:
        return TokenData(**payload)
    except ValueError:
        raise CREDENTIALS_ERROR from None


def get_current_user(
    token_data: TokenData = Depends(get_current_user_token),
    db: Session = Depends(get_db),
) -> User:
    user = db.query(User).filter(User.id == token_data.id).first()
    if not user:
        raise CREDENTIALS_ERROR
    if user.account_status != AccountStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is not active",
        )
    return user


def get_optional_current_user(
    token: str | None = Depends(oauth2_scheme_optional),
    db: Session = Depends(get_db),
) -> User | None:
    if not token:
        return None
    payload = decode_token(token, ACCESS_TOKEN_TYPE)
    if not payload:
        return None
    try:
        token_data = TokenData(**payload)
    except ValueError:
        return None
    return (
        db.query(User)
        .filter(
            User.id == token_data.id,
            User.account_status == AccountStatus.ACTIVE,
        )
        .first()
    )
