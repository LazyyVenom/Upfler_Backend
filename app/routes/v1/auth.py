from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from jose import JWTError
from app.core.security import verify_password, create_access_token, create_refresh_token, decode_token
from app.schemas.auth import Token, UserLogin, UserRegister
from app.models.users import AccountStatus
from app.models.users import Users
from app.db.database import get_db

router = APIRouter(prefix="/auth", tags=["Authentication"])

class RefreshTokenRequest(BaseModel):
    refresh_token: str

@router.post("/login", response_model=Token)
def login(user_in: UserLogin, db: Session = Depends(get_db)):
    user = db.query(Users).filter(
        (Users.username == user_in.identifier) | (Users.email == user_in.identifier)
    ).first()
    
    if not user or not verify_password(user_in.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if user.account_status != AccountStatus.ACTIVE:
        raise HTTPException(status_code=403, detail="User not active")

    token_data = {"id": user.id, "role": user.account_type.value}

    access_token = create_access_token(token_data)
    refresh_token = create_refresh_token(token_data)

    return {"access_token": access_token, "refresh_token": refresh_token, "token_type": "bearer"}

@router.post("/refresh-token", response_model=Token)
def refresh_token(request: RefreshTokenRequest, db: Session = Depends(get_db)):
    try:
        payload = decode_token(request.refresh_token)
        user_id = payload.get("id")
    except JWTError:
        raise HTTPException(status_code=401, detail="Tampered refresh token")
    except:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    user = db.query(Users).filter(Users.id == user_id).first()

    if not user or user.account_status != AccountStatus.ACTIVE:
        raise HTTPException(status_code=401, detail="Invalid user")

    token_data = {"id": user.id, "role": user.account_type.value}

    access_token = create_access_token(token_data)
    refresh_token = create_refresh_token(token_data)

    return {"access_token": access_token, "refresh_token": refresh_token, "token_type": "bearer"}

@router.post("/register", response_model=Token)
def register_user(request: UserRegister, db: Session = Depends(get_db)):
    pass