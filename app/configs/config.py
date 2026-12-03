from pathlib import Path
from typing import Annotated, Literal

from pydantic import PostgresDsn, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

MIN_PRODUCTION_KEY_LENGTH = 32


class Settings(BaseSettings):
    ENVIRONMENT: Literal["development", "test", "production"] = "development"
    DATABASE_URL: PostgresDsn

    SECRET_KEY: SecretStr

    GOOGLE_OAUTH_CLIENT_ID: str
    GOOGLE_OAUTH_CLIENT_SECRET: SecretStr
    GOOGLE_REDIRECT_URL: str
    GOOGLE_MOBILE_CLIENT_IDS: str = ""
    SESSION_SECRET_KEY: SecretStr

    DEBUG: bool = False
    EMAIL_SIGNUP_ENABLED: bool = False
    WEB_GOOGLE_REDIRECT: str = "https://upfler.com/google-callback"
    MOBILE_GOOGLE_REDIRECT: str = "upfler://auth"
    FRONTEND_OAUTH_REDIRECT: str = "http://localhost:5173/google-callback"
    MOBILE_OAUTH_REDIRECT: str = "upfler://auth/callback"
    CORS_ORIGINS: Annotated[list[str], NoDecode] = ["http://localhost:5173"]
    TRUSTED_HOSTS: Annotated[list[str], NoDecode] = ["*"]
    POSTHOG_API_KEY: str = ""
    POSTHOG_HOST: str = "https://us.i.posthog.com"
    POSTHOG_ENVIRONMENT: str = "development"
    POSTHOG_OTEL_ENABLED: bool = True
    BASE_DIR: Path = Path(__file__).parent.parent.parent

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @field_validator("CORS_ORIGINS", "TRUSTED_HOSTS", mode="before")
    @classmethod
    def split_list(cls, value):
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @model_validator(mode="after")
    def check_production(self):
        if self.ENVIRONMENT != "production":
            return self
        for name in ("SECRET_KEY", "SESSION_SECRET_KEY"):
            if len(getattr(self, name).get_secret_value()) < MIN_PRODUCTION_KEY_LENGTH:
                raise ValueError(
                    f"{name} must be at least {MIN_PRODUCTION_KEY_LENGTH} characters in production"
                )
        if not self.TRUSTED_HOSTS or "*" in self.TRUSTED_HOSTS:
            raise ValueError("TRUSTED_HOSTS must list explicit hosts in production")
        if self.DEBUG:
            raise ValueError("DEBUG must be off in production")
        return self

    @property
    def google_mobile_client_ids(self) -> list[str]:
        return [item.strip() for item in self.GOOGLE_MOBILE_CLIENT_IDS.split(",") if item.strip()]

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"


settings = Settings()
