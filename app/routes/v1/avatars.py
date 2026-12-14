from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.core.rate_limit import AVATAR_SAVES, limit_user
from app.db.database import get_db
from app.models.users import User
from app.schemas.avatars import (
    AvatarManifestResponse,
    AvatarSaveRequest,
    UserAvatarResponse,
    decode_svg_data,
    is_safe_svg,
)
from app.services.avatars import (
    get_avatar_manifest,
    get_public_avatar,
    get_user_avatar,
    save_user_avatar,
)

router = APIRouter(prefix="/avatars", tags=["Avatars"])

SVG_HEADERS = {
    "Cache-Control": "public, max-age=300, must-revalidate",
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
    "X-Content-Type-Options": "nosniff",
}


@router.get(
    "/manifest",
    response_model=AvatarManifestResponse,
    dependencies=[Depends(get_current_user)],
)
def fetch_manifest(db: Session = Depends(get_db)):
    return get_avatar_manifest(db)


@router.get("/me", response_model=UserAvatarResponse)
def get_my_avatar(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_user_avatar(db, user)


@router.put("/me", response_model=UserAvatarResponse, dependencies=[limit_user(AVATAR_SAVES)])
def update_my_avatar(
    payload: AvatarSaveRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return save_user_avatar(db, user, payload)


@router.get("/{username}.svg")
def get_avatar_svg(username: str, request: Request, db: Session = Depends(get_db)):
    user_avatar = get_public_avatar(db, username)
    markup = decode_svg_data(user_avatar.svg_data)
    if markup is None or not is_safe_svg(markup):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Avatar not found")

    etag = f'"{user_avatar.user_id}-{user_avatar.version}"'
    headers = {**SVG_HEADERS, "ETag": etag}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    return Response(content=markup, media_type="image/svg+xml", headers=headers)
