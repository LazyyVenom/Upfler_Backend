from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import PostgresDsn, SecretStr
from pathlib import Path

class Settings(BaseSettings):
    # Database
    DATABASE_URL: PostgresDsn
    
    # Redis
    REDIS_HOST: str
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0
    
    # Security
    SECRET_KEY: SecretStr
    ALGORITHM: str
    ACCESS_TOKEN_EXPIRE_MINUTES: int
    REFRESH_TOKEN_EXPIRE_DAYS: int

    # GOOGLE OAUTH
    GOOGLE_OAUTH_CLIENT_ID: str
    GOOGLE_OAUTH_CLIENT_SECRET: SecretStr
    GOOGLE_REDIRECT_URL: str
    SESSION_SECRET_KEY: SecretStr

    # Others
    DEBUG: bool = True
    FRONTEND_OAUTH_REDIRECT: str
    BASE_DIR: Path = Path(__file__).parent.parent.parent

    model_config = SettingsConfigDict(env_file=".env")

settings = Settings()