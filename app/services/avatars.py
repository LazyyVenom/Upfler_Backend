from collections import defaultdict

from fastapi import HTTPException, status
from sqlalchemy import func, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.avatars import AvatarAsset, UserAvatar
from app.models.users import User
from app.schemas.avatars import (
    AvatarAssetResponse,
    AvatarManifestResponse,
    AvatarSaveRequest,
    UserAvatarResponse,
)
from app.services.visibility import active_user_clause


def get_avatar_manifest(db: Session) -> AvatarManifestResponse:
    assets = (
        db.query(AvatarAsset)
        .filter(AvatarAsset.is_active.is_(True))
        .order_by(AvatarAsset.name.asc())
        .all()
    )
    items_by_slot: dict[str, list[AvatarAssetResponse]] = defaultdict(list)

    for asset in assets:
        items_by_slot[asset.slot].append(
            AvatarAssetResponse(
                slug=asset.slug,
                slot=asset.slot,
                name=asset.name,
                color_channel=asset.color_channel,
            )
        )

    return AvatarManifestResponse(items_by_slot=dict(items_by_slot))


def get_user_avatar(db: Session, user: User) -> UserAvatarResponse:
    user_avatar = db.query(UserAvatar).filter(UserAvatar.user_id == user.id).first()
    if not user_avatar:
        return UserAvatarResponse(loadout={}, svg_data="", version=1)

    return UserAvatarResponse(
        loadout=user_avatar.loadout or {},
        svg_data=user_avatar.svg_data or "",
        version=user_avatar.version,
    )


def _check_loadout(db: Session, loadout: dict[str, str | None]) -> None:
    equipped = [(slot, value) for slot, value in loadout.items() if value is not None]
    if not equipped:
        return
    catalog_slots = {
        row.slot
        for row in db.query(AvatarAsset.slot)
        .filter(AvatarAsset.slot.in_([slot for slot, _ in equipped]))
        .distinct()
    }
    to_check = [(slot, value) for slot, value in equipped if slot in catalog_slots]
    if not to_check:
        return
    known = {
        (asset.slot, asset.slug): asset
        for asset in db.query(AvatarAsset).filter(
            tuple_(AvatarAsset.slot, AvatarAsset.slug).in_(to_check),
            AvatarAsset.is_active.is_(True),
        )
    }
    missing = [pair for pair in to_check if pair not in known]
    if missing:
        slot, value = missing[0]
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unknown item: {slot}/{value}",
        )


def save_user_avatar(db: Session, user: User, payload: AvatarSaveRequest) -> UserAvatarResponse:
    _check_loadout(db, payload.loadout)
    statement = insert(UserAvatar).values(
        user_id=user.id,
        loadout=payload.loadout,
        svg_data=payload.svg_data,
        version=1,
    )
    loadout, svg_data, version = db.execute(
        statement.on_conflict_do_update(
            index_elements=[UserAvatar.user_id],
            set_={
                "loadout": statement.excluded.loadout,
                "svg_data": statement.excluded.svg_data,
                "version": UserAvatar.version + 1,
                "updated_at": func.now(),
            },
        ).returning(UserAvatar.loadout, UserAvatar.svg_data, UserAvatar.version)
    ).one()
    db.commit()

    return UserAvatarResponse(loadout=loadout, svg_data=svg_data, version=version)


def get_public_avatar(db: Session, username: str) -> UserAvatar:
    user_avatar = (
        db.query(UserAvatar)
        .join(User, User.id == UserAvatar.user_id)
        .filter(
            User.username == username,
            active_user_clause(),
        )
        .first()
    )
    if not user_avatar or not user_avatar.svg_data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Avatar not found")
    return user_avatar
