from pydantic import BaseModel


class AuthorInfo(BaseModel):
    username: str
    name: str
    avatar_url: str | None = None
    level: int = 1
    tier_name: str = "Stray"
