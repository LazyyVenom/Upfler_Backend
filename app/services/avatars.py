from typing import Any, Dict, List
from collections import defaultdict
from fastapi import HTTPException, status
from sqlalchemy import func, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.avatars import AssetTier, AvatarAsset, UserAvatar
from app.models.habits.user_habits import UserHabit
from app.models.users import AccountType, User
from app.schemas.avatars import (
    AvatarAssetResponse,
    AvatarManifestResponse,
    AvatarSaveRequest,
    UserAvatarResponse,
)
from app.services.treasure import has_card_unlock
from app.services.xp import get_xp_status


def get_user_level(db: Session, user: User) -> int:
    """Calculates the user level from XP."""
    xp_info = get_xp_status(db, user.xp_points or 0)
    return xp_info.get("level", 0)


def is_user_premium(user: User) -> bool:
    """Checks if the user has an active membership or admin privileges."""
    if user.account_type in (AccountType.ADMIN, AccountType.MOD):
        return True
    return getattr(user, "is_premium", False)


def get_best_streak(db: Session, user: User) -> int:
    return (
        db.query(func.max(UserHabit.current_streak_count))
        .filter(UserHabit.user_id == user.id)
        .scalar()
        or 0
    )


def evaluate_asset_unlocked(
    db: Session,
    asset: AvatarAsset,
    user: User,
    user_level: int,
    is_premium: bool,
    best_streak: int = 0,
) -> bool:
    """Evaluates whether an asset is unlocked for a given user at runtime."""
    tier = asset.tier
    if tier == AssetTier.FREE.value:
        return True
    if tier == AssetTier.PREMIUM.value:
        return is_premium
    if tier == AssetTier.LEVEL.value:
        return user_level >= asset.required_value
    if tier == AssetTier.STREAK.value:
        return best_streak >= asset.required_value
    if tier == AssetTier.CARD.value:
        return has_card_unlock(db, user.id, f"{asset.slot}:{asset.slug}")
    return False


def get_avatar_manifest(db: Session, user: User) -> AvatarManifestResponse:
    """
    Returns all active avatar assets grouped by slot, annotated with runtime unlock status.
    """
    assets = (
        db.query(AvatarAsset)
        .filter(AvatarAsset.is_active == True)
        .order_by(AvatarAsset.required_value.asc(), AvatarAsset.name.asc())
        .all()
    )

    user_level = get_user_level(db, user)
    premium_status = is_user_premium(user)
    best_streak = get_best_streak(db, user)

    items_by_slot: Dict[str, List[AvatarAssetResponse]] = defaultdict(list)

    for asset in assets:
        is_unlocked = evaluate_asset_unlocked(
            db, asset, user, user_level, premium_status, best_streak
        )
        item_response = AvatarAssetResponse(
            slug=asset.slug,
            slot=asset.slot,
            name=asset.name,
            tier=asset.tier,
            required_value=asset.required_value,
            color_channel=asset.color_channel,
            is_unlocked=is_unlocked,
        )
        items_by_slot[asset.slot].append(item_response)

    return AvatarManifestResponse(items_by_slot=dict(items_by_slot))


def get_user_avatar(db: Session, user: User) -> UserAvatarResponse:
    """Fetches the user's equipped avatar state or returns empty defaults."""
    user_avatar = (
        db.query(UserAvatar).filter(UserAvatar.user_id == user.id).first()
    )
    if not user_avatar:
        return UserAvatarResponse(loadout={}, svg_data="", version=1)

    return UserAvatarResponse(
        loadout=user_avatar.loadout or {},
        svg_data=user_avatar.svg_data or "",
        version=user_avatar.version,
    )


def save_user_avatar(
    db: Session, user: User, payload: AvatarSaveRequest
) -> UserAvatarResponse:
    """
    Validates that equipped items are unlocked, then saves the loadout and pre-rendered SVG.
    """
    equipped = [
        (slot, value)
        for slot, value in (payload.loadout or {}).items()
        if isinstance(value, str)
    ]
    if equipped:
        known = {
            (asset.slot, asset.slug): asset
            for asset in db.query(AvatarAsset).filter(
                tuple_(AvatarAsset.slot, AvatarAsset.slug).in_(equipped)
            )
        }
        if known:
            user_level = get_user_level(db, user)
            premium_status = is_user_premium(user)
            best_streak = get_best_streak(db, user)
            for (slot, value), asset in known.items():
                if not evaluate_asset_unlocked(
                    db, asset, user, user_level, premium_status, best_streak
                ):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail=f"Locked item: {slot}/{value}",
                    )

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


def get_avatar_svg_by_username(db: Session, username: str) -> str:
    """
    Fetches raw SVG data string for a given username.
    """
    user = (
        db.query(User)
        .filter(User.username == username, User.deleted_at.is_(None))
        .first()
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found"
        )

    user_avatar = (
        db.query(UserAvatar).filter(UserAvatar.user_id == user.id).first()
    )
    if not user_avatar or not user_avatar.svg_data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Avatar not found"
        )

    return user_avatar.svg_data
