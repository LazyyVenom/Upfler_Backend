from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.models.users import User
from app.schemas.avatars import (
    AvatarManifestResponse,
    AvatarSaveRequest,
    UserAvatarResponse,
)
from app.services.avatars import (
    get_avatar_manifest,
    get_avatar_svg_by_username,
    get_user_avatar,
    save_user_avatar,
)

router = APIRouter(prefix="/avatars", tags=["Avatars"])


@router.get("/manifest", response_model=AvatarManifestResponse)
def fetch_manifest(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Fetches the full avatar asset catalog with runtime unlock flags for the authenticated user."""
    return get_avatar_manifest(db, user)


@router.get("/me", response_model=UserAvatarResponse)
def get_my_avatar(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Fetches the current user's active avatar loadout."""
    return get_user_avatar(db, user)


@router.put("/me", response_model=UserAvatarResponse)
def update_my_avatar(
    payload: AvatarSaveRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Saves the user's active avatar loadout and pre-rendered vector cache."""
    return save_user_avatar(db, user, payload)


@router.get("/{username}.svg")
def get_avatar_svg(username: str, db: Session = Depends(get_db)):
    """Serves the raw SVG for public embeds, profile cards, and feeds with edge caching."""
    svg_content = get_avatar_svg_by_username(db, username)
    
    # If the stored string is a data URI, extract the raw SVG XML
    if svg_content.startswith("data:image/svg+xml;utf8,"):
        svg_content = svg_content[len("data:image/svg+xml;utf8,") :]
    elif svg_content.startswith("data:image/svg+xml,"):
        svg_content = svg_content[len("data:image/svg+xml,") :]

    return Response(
        content=svg_content,
        media_type="image/svg+xml",
        headers={
            "Cache-Control": "public, max-age=31536000, immutable",
        },
    )
