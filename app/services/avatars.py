from collections import defaultdict
from dataclasses import dataclass

from fastapi import HTTPException, status
from sqlalchemy import func, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.avatars import AssetTier, AvatarAsset, UserAvatar
from app.models.habits.user_habits import UserHabit
from app.models.treasure import CollectibleCard, UserCard
from app.models.users import AccountStatus, AccountType, User
from app.schemas.avatars import (
    AvatarAssetResponse,
    AvatarManifestResponse,
    AvatarSaveRequest,
    UserAvatarResponse,
)
from app.services.xp import get_xp_status


@dataclass(frozen=True)
class UnlockContext:
    level: int
    is_premium: bool
    best_streak: int
    card_ids: frozenset[str]


def get_user_level(db: Session, user: User) -> int:
    return get_xp_status(db, user.xp_points or 0).get("level", 0)


def is_user_premium(user: User) -> bool:
    return user.account_type in (AccountType.ADMIN, AccountType.MOD)


def get_best_streak(db: Session, user: User) -> int:
    return (
        db.query(func.max(UserHabit.current_streak_count))
        .filter(UserHabit.user_id == user.id)
        .scalar()
        or 0
    )


def get_unlocked_card_ids(db: Session, user: User) -> frozenset[str]:
    rows = (
        db.query(UserCard.card_id)
        .join(CollectibleCard, CollectibleCard.id == UserCard.card_id)
        .filter(UserCard.user_id == user.id, UserCard.count >= CollectibleCard.required_count)
        .all()
    )
    return frozenset(row.card_id for row in rows)


def build_unlock_context(db: Session, user: User) -> UnlockContext:
    return UnlockContext(
        level=get_user_level(db, user),
        is_premium=is_user_premium(user),
        best_streak=get_best_streak(db, user),
        card_ids=get_unlocked_card_ids(db, user),
    )


def evaluate_asset_unlocked(asset: AvatarAsset, context: UnlockContext) -> bool:
    tier = asset.tier
    if tier == AssetTier.FREE.value:
        return True
    if tier == AssetTier.PREMIUM.value:
        return context.is_premium
    if tier == AssetTier.LEVEL.value:
        return context.level >= asset.required_value
    if tier == AssetTier.STREAK.value:
        return context.best_streak >= asset.required_value
    if tier == AssetTier.CARD.value:
        return f"{asset.slot}:{asset.slug}" in context.card_ids
    return False


def get_avatar_manifest(db: Session, user: User) -> AvatarManifestResponse:
    assets = (
        db.query(AvatarAsset)
        .filter(AvatarAsset.is_active.is_(True))
        .order_by(AvatarAsset.required_value.asc(), AvatarAsset.name.asc())
        .all()
    )
    context = build_unlock_context(db, user)
    items_by_slot: dict[str, list[AvatarAssetResponse]] = defaultdict(list)

    for asset in assets:
        items_by_slot[asset.slot].append(
            AvatarAssetResponse(
                slug=asset.slug,
                slot=asset.slot,
                name=asset.name,
                tier=asset.tier,
                required_value=asset.required_value,
                color_channel=asset.color_channel,
                is_unlocked=evaluate_asset_unlocked(asset, context),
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


def _check_loadout(db: Session, user: User, loadout: dict[str, str | None]) -> None:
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
    context = build_unlock_context(db, user)
    for (slot, value), asset in known.items():
        if not evaluate_asset_unlocked(asset, context):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Locked item: {slot}/{value}",
            )


def save_user_avatar(
    db: Session, user: User, payload: AvatarSaveRequest
) -> UserAvatarResponse:
    _check_loadout(db, user, payload.loadout)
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
            User.deleted_at.is_(None),
            User.account_status == AccountStatus.ACTIVE,
        )
        .first()
    )
    if not user_avatar or not user_avatar.svg_data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Avatar not found")
    return user_avatar
