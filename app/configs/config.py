from pathlib import Path
from typing import Annotated, Literal

from pydantic import PostgresDsn, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

MIN_PRODUCTION_KEY_LENGTH = 32
SECRET_FIELDS = (
    "SECRET_KEY",
    "SESSION_SECRET_KEY",
    "GOOGLE_OAUTH_CLIENT_SECRET",
    "APPLE_PRIVATE_KEY",
    "POSTHOG_PERSONAL_API_KEY",
)


def looks_like_placeholder(value: str) -> bool:
    return "<" in value or "generate" in value.lower()


class Settings(BaseSettings):
    ENVIRONMENT: Literal["development", "test", "production"]
    DATABASE_URL: PostgresDsn
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 5

    SECRET_KEY: SecretStr

    GOOGLE_OAUTH_CLIENT_ID: str
    GOOGLE_OAUTH_CLIENT_SECRET: SecretStr
    GOOGLE_REDIRECT_URL: str
    SESSION_SECRET_KEY: SecretStr

    DEBUG: bool = False
    EMAIL_SIGNUP_ENABLED: bool = False
    AUTO_HIDE_REPORT_THRESHOLD: int = 5
    WEB_GOOGLE_REDIRECT: str = "https://upfler.com/google-callback"
    MOBILE_GOOGLE_REDIRECT: str = "upfler://auth"
    APPLE_CLIENT_IDS: Annotated[list[str], NoDecode] = []
    APPLE_TEAM_ID: str = ""
    APPLE_KEY_ID: str = ""
    APPLE_PRIVATE_KEY: SecretStr = SecretStr("")
    CORS_ORIGINS: Annotated[list[str], NoDecode] = ["http://localhost:5173"]
    TRUSTED_HOSTS: Annotated[list[str], NoDecode] = ["*"]
    POSTHOG_API_KEY: str = ""
    POSTHOG_HOST: str = "https://us.i.posthog.com"
    POSTHOG_ENVIRONMENT: str = "development"
    POSTHOG_OTEL_ENABLED: bool = True
    POSTHOG_PERSONAL_API_KEY: SecretStr = SecretStr("")
    POSTHOG_PROJECT_ID: str = ""
    BASE_DIR: Path = Path(__file__).parent.parent.parent
    WEB_INDEX_HTML: Path = Path("/var/www/upfler/shell.html")

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @field_validator("CORS_ORIGINS", "TRUSTED_HOSTS", "APPLE_CLIENT_IDS", mode="before")
    @classmethod
    def split_list(cls, value):
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @model_validator(mode="after")
    def check_apple_revocation(self):
        parts = (self.APPLE_TEAM_ID, self.APPLE_KEY_ID, self.APPLE_PRIVATE_KEY.get_secret_value())
        if any(parts) and not all(parts):
            raise ValueError(
                "APPLE_TEAM_ID, APPLE_KEY_ID and APPLE_PRIVATE_KEY must be set together"
            )
        return self

    @model_validator(mode="after")
    def check_production(self):
        if self.ENVIRONMENT != "production":
            return self
        if not self.APPLE_CLIENT_IDS:
            raise ValueError("APPLE_CLIENT_IDS must be set in production")
        for name in ("SECRET_KEY", "SESSION_SECRET_KEY"):
            if len(getattr(self, name).get_secret_value()) < MIN_PRODUCTION_KEY_LENGTH:
                raise ValueError(
                    f"{name} must be at least {MIN_PRODUCTION_KEY_LENGTH} characters in production"
                )
        for name in SECRET_FIELDS:
            if looks_like_placeholder(getattr(self, name).get_secret_value()):
                raise ValueError(f"{name} still holds a placeholder value")
        if self.SECRET_KEY.get_secret_value() == self.SESSION_SECRET_KEY.get_secret_value():
            raise ValueError("SECRET_KEY and SESSION_SECRET_KEY must be different in production")
        if "*" in self.CORS_ORIGINS:
            raise ValueError("CORS_ORIGINS must list explicit origins in production")
        if not self.TRUSTED_HOSTS or "*" in self.TRUSTED_HOSTS:
            raise ValueError("TRUSTED_HOSTS must list explicit hosts in production")
        if self.DEBUG:
            raise ValueError("DEBUG must be off in production")
        return self

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"

    @property
    def apple_revocation_enabled(self) -> bool:
        return bool(self.APPLE_TEAM_ID)

    @property
    def posthog_person_deletion_enabled(self) -> bool:
        return bool(self.POSTHOG_PERSONAL_API_KEY.get_secret_value() and self.POSTHOG_PROJECT_ID)

    @property
    def posthog_api_host(self) -> str:
        return self.POSTHOG_HOST.rstrip("/").replace(".i.posthog.com", ".posthog.com")


settings = Settings()
