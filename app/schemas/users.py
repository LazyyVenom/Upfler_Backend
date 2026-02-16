from pydantic import BaseModel, EmailStr
from typing import Optional

class UserResponse(BaseModel):
    email: EmailStr
    username: str
    first_name: str
    last_name: str
    bio: Optional[str]
    avatar_url: Optional[str]
    country_code: Optional[str]
    xp_points: int