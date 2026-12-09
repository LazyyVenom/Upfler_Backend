from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, EmailStr, Field

from app.utils.username import UsernameStr

PASSWORD_MAX_BYTES = 72


def _within_bcrypt_limit(value: str) -> str:
    if len(value.encode()) > PASSWORD_MAX_BYTES:
        raise ValueError(f"Password must be at most {PASSWORD_MAX_BYTES} bytes")
    return value


OpaqueTokenStr = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,256}$")]
NormalizedEmail = Annotated[EmailStr, AfterValidator(lambda v: v.lower())]
PasswordStr = Annotated[str, Field(min_length=8), AfterValidator(_within_bcrypt_limit)]


class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    sub: UUID
    sid: UUID
    auth_time: int


class UserLogin(BaseModel):
    identifier: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class UserRegister(BaseModel):
    email: NormalizedEmail
    username: UsernameStr
    first_name: str = Field(min_length=1, max_length=50)
    last_name: str = Field(default="", max_length=50)
    password: PasswordStr


class RefreshTokenRequest(BaseModel):
    refresh_token: OpaqueTokenStr


class DeviceTokenRequest(BaseModel):
    client: Literal["watch"]


class GoogleCodeExchangeRequest(BaseModel):
    code: OpaqueTokenStr
    code_verifier: str = Field(pattern=r"^[A-Za-z0-9._~-]{43,128}$")
    username: UsernameStr | None = None


class AppleSignInRequest(BaseModel):
    identity_token: str = Field(min_length=1, max_length=4096)
    nonce: str = Field(pattern=r"^[A-Za-z0-9._~-]{32,128}$")
    authorization_code: str | None = Field(default=None, pattern=r"^[A-Za-z0-9._-]{1,512}$")
    first_name: str | None = Field(default=None, max_length=50)
    last_name: str | None = Field(default=None, max_length=50)
