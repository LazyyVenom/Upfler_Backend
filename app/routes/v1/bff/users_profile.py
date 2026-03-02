from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.orm import Session
from app.core.dependencies import get_current_user
from app.models.users import User
from app.models.categories import Category
from app.models.user_interests import UserInterest
from app.db.database import get_db
from app.schemas.bff.users_profile import UserProfileResponse
from app.models.avatars import Avatar


router = APIRouter(prefix="/users/profile", tags=["User Profile"])


@router.get("/{username}", response_model=UserProfileResponse)
def get_user_profile(
    username: str = Path(..., title="Username for getting profile"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    req_user = db.query(User).filter(User.username == username).first()

    if not req_user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)

    response = {
        "mine": req_user.username == user.username,
        "username": username,
        "name": req_user.name,
        "country_code": req_user.country_code if req_user.country_code else "",
        "xp_points": req_user.xp_points,
    }
    if req_user.avatar_id:
        response["avatar_url"] = (
            db.query(Avatar).filter(Avatar.id == req_user.avatar_id).first()
        )
    else:
        response["avatar_url"] = ""

    user_id = req_user.id
    categories = (
        db.query(Category)
        .join(UserInterest, UserInterest.category_id == Category.id)
        .filter(UserInterest.user_id == user_id)
    ).all()

    return response
