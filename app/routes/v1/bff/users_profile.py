from fastapi import APIRouter, Depends, Path
from sqlalchemy.orm import Session

from app.core.dependencies import get_optional_current_user
from app.db.database import get_db
from app.models.users import User
from app.schemas.bff.users_profile import UserProfileResponse
from app.services.profile import build_user_profile
from app.services.users import get_user_by_username

router = APIRouter(prefix="/users/profile", tags=["User Profile"])


@router.get("/{username}", response_model=UserProfileResponse)
def get_user_profile(
    username: str = Path(..., title="Username for getting profile"),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_current_user),
):
    target = get_user_by_username(db, username, user)
    return build_user_profile(db, user, target)
