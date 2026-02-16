from pydantic import BaseModel, EmailStr
from app.utils.username_utils import UsernameStr

class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"

class TokenData(BaseModel):
    id: str
    role: str

class UserLogin(BaseModel):
    identifier: str
    password: str

class UserRegister(BaseModel):
    email: EmailStr
    username: UsernameStr
    first_name: str
    last_name: str
    password: str

class RefreshTokenRequest(BaseModel):
    refresh_token: str