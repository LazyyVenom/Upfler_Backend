from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.orm import Session
from app.core.dependencies import get_current_user
from app.models.users import User
from app.db.database import get_db
from app.schemas.bff.users_profile import UserProfileResponse
from app.models.avatars import Avatar
from app.models.follows import Follow
from app.models.social_profiles import SocialProfile
from app.utils.xp_status_utils import get_xp_status
from app.utils.habits_utils import get_user_habit_progress, get_user_habit_templates
from app.utils.user_categories_utils import get_user_categories
from app.utils.social_features_utils import users_follow_status
from app.utils.goals_utils import get_user_goals
from app.utils.tasks_utils import get_user_tasks
from app.utils.publishing_wise_utils import get_publishing_status_wise_data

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
        "bio": req_user.bio,
        "country_code": req_user.country_code if req_user.country_code else "",
    }
    if req_user.avatar_id:
        response["avatar_url"] = (
            db.query(Avatar).filter(Avatar.id == req_user.avatar_id).first().url
        )
    else:
        response["avatar_url"] = ""

    response["followers"] = (
        db.query(Follow).filter(Follow.follower_id == req_user.id).count()
    )
    response["following"] = (
        db.query(Follow).filter(Follow.following_id == req_user.id).count()
    )
    response["interests"] = get_user_categories(db, req_user.id)
    response["xp_status"] = get_xp_status(db, cur_xp=req_user.xp_points)
    response["social_profiles"] = (
        db.query(SocialProfile).filter(SocialProfile.user_id == req_user.id).all()
    )
    response["habit_templates"] = get_user_habit_templates(db, req_user.id).all()
    follow_unfollow_status = users_follow_status(db, req_user.id, user.id)
    is_user_friends = follow_unfollow_status["friends"] or response["mine"]
    response["follows_you"] = follow_unfollow_status["follows_you"]
    response["you_follow"] = follow_unfollow_status["you_follow"]
    response["user_progress"] = get_publishing_status_wise_data(
        get_user_habit_progress(db, req_user.id),
        mine=response["mine"],
        friends=is_user_friends,
    )
    response["goals"] = get_publishing_status_wise_data(
        get_user_goals(db, req_user.id),
        mine=response["mine"],
        friends=is_user_friends,
    )
    response["tasks"] = get_publishing_status_wise_data(
        get_user_tasks(db, req_user.id),
        mine=response["mine"],
        friends=is_user_friends,
    )

    return response
