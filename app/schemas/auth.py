from pydantic import BaseModel, EmailStr, Field

from app.utils.username import UsernameStr


class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    id: str
    role: str


class UserLogin(BaseModel):
    identifier: str = Field(min_length=1)
    password: str = Field(min_length=1)


class UserRegister(BaseModel):
    email: EmailStr
    username: UsernameStr
    first_name: str = Field(min_length=1, max_length=50)
    last_name: str = Field(default="", max_length=50)
    password: str = Field(min_length=8, max_length=72)


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(min_length=1)
