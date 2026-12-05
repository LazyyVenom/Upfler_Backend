from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.rate_limit import APPLE_IP, limit_ip
from app.db.database import get_db
from app.schemas.auth import AppleSignInRequest, Token
from app.services.apple_auth import sign_in_with_apple

router = APIRouter(prefix="/auth/apple", tags=["Apple Authentication"])


@router.post("", response_model=Token, dependencies=[limit_ip(APPLE_IP)])
def apple_sign_in(body: AppleSignInRequest, db: Session = Depends(get_db)):
    return sign_in_with_apple(db, body)
