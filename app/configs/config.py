from pathlib import Path
from typing import Annotated

from pydantic import PostgresDsn, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: PostgresDsn

    SECRET_KEY: SecretStr
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 5

    GOOGLE_OAUTH_CLIENT_ID: str
    GOOGLE_OAUTH_CLIENT_SECRET: SecretStr
    GOOGLE_REDIRECT_URL: str
    GOOGLE_MOBILE_CLIENT_IDS: str = ""
    SESSION_SECRET_KEY: SecretStr

    DEBUG: bool = False
    EMAIL_SIGNUP_ENABLED: bool = False
    FRONTEND_OAUTH_REDIRECT: str
    MOBILE_OAUTH_REDIRECT: str = "upfler://auth/callback"
    CORS_ORIGINS: Annotated[list[str], NoDecode] = ["http://localhost:5173"]
    POSTHOG_API_KEY: str = ""
    POSTHOG_HOST: str = "https://us.i.posthog.com"
    POSTHOG_ENVIRONMENT: str = "development"
    POSTHOG_OTEL_ENABLED: bool = True
    BASE_DIR: Path = Path(__file__).parent.parent.parent

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def split_origins(cls, value):
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @property
    def google_mobile_client_ids(self) -> list[str]:
        return [
            client_id.strip()
            for client_id in self.GOOGLE_MOBILE_CLIENT_IDS.split(",")
            if client_id.strip()
        ]


settings = Settings()
