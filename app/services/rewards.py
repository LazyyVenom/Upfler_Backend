from dataclasses import replace
from datetime import datetime, time
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.levels import Level
from app.models.rewards import RewardEvent, RewardSource, UserWallet
from app.models.users import User
from app.schemas.rewards import RewardSummary
from app.services.reward_rules import (
    DAILY_XP_CAPS,
    REWARD_RULES,
    RewardBundle,
    level_up_chest_tier,
)
from app.utils.dates import local_today


def level_for(db: Session, xp: int) -> int:
    return (
        db.query(func.max(Level.level_number)).filter(Level.required_xp <= xp).scalar() or 0
    )


def get_wallet(db: Session, user_id) -> UserWallet:
    db.execute(insert(UserWallet).values(user_id=user_id).on_conflict_do_nothing())
    return db.query(UserWallet).filter(UserWallet.user_id == user_id).with_for_update().one()


def spend_treats(db: Session, user_id, amount: int) -> None:
    wallet = get_wallet(db, user_id)
    if wallet.treats < amount:
        raise HTTPException(status.HTTP_409_CONFLICT, "Not enough treats")
    wallet.treats -= amount


def _xp_earned_today(db: Session, user: User, source: RewardSource) -> int:
    zone = ZoneInfo(user.timezone or "UTC")
    start = datetime.combine(local_today(user.timezone), time.min, tzinfo=zone)
    return (
        db.query(func.coalesce(func.sum(RewardEvent.xp), 0))
        .filter(
            RewardEvent.user_id == user.id,
            RewardEvent.source_type == source.value,
            RewardEvent.created_at >= start,
        )
        .scalar()
    )


def _capped(db: Session, user: User, source: RewardSource, bundle: RewardBundle) -> RewardBundle:
    cap = DAILY_XP_CAPS.get(source)
    if cap is None:
        return bundle
    remaining = max(cap - _xp_earned_today(db, user, source), 0)
    return replace(bundle, xp=min(bundle.xp, remaining))


def apply_side_effects(
    db: Session,
    user: User,
    source: RewardSource,
    bundle: RewardBundle,
    sign: int,
    source_id: str | None = None,
) -> None:
    if sign > 0 and source == RewardSource.STARTER_PACK and source_id == "v1":
        from app.services.treasure import STARTER_CHESTS, grant_chest

        for tier, count in STARTER_CHESTS.items():
            grant_chest(db, user.id, tier.value, count)
    if sign > 0 and bundle.chest_tier:
        from app.services.treasure import grant_chest

        grant_chest(db, user.id, bundle.chest_tier)
    if bundle.pet_xp:
        from app.services.pets import apply_reward_to_primary_pet

        apply_reward_to_primary_pet(db, user, source, bundle, sign)


def award(
    db: Session,
    user: User,
    source: RewardSource,
    source_id: str,
    bundle: RewardBundle | None = None,
) -> RewardSummary | None:
    bundle = _capped(db, user, source, bundle or REWARD_RULES[source])
    inserted = db.execute(
        insert(RewardEvent)
        .values(
            user_id=user.id,
            source_type=source.value,
            source_id=str(source_id),
            xp=bundle.xp,
            treats=bundle.treats,
            pet_xp=bundle.pet_xp,
            chest_tier=bundle.chest_tier,
        )
        .on_conflict_do_nothing(constraint="reward_event_source_uc")
        .returning(RewardEvent.id)
    ).scalar_one_or_none()
    if inserted is None:
        return None

    before = level_for(db, user.xp_points or 0)
    user.xp_points = (user.xp_points or 0) + bundle.xp
    get_wallet(db, user.id).treats += bundle.treats
    apply_side_effects(db, user, source, bundle, 1, source_id=str(source_id))
    after = level_for(db, user.xp_points)

    leveled_up = after > before
    if leveled_up:
        for level in range(before + 1, after + 1):
            award(
                db,
                user,
                RewardSource.LEVEL_UP,
                str(level),
                RewardBundle(chest_tier=level_up_chest_tier(level)),
            )

    return RewardSummary(
        xp=bundle.xp,
        treats=bundle.treats,
        pet_xp=bundle.pet_xp,
        chest_tier=bundle.chest_tier,
        leveled_up=leveled_up,
        new_level=after if leveled_up else None,
    )


def revoke(db: Session, user: User, source: RewardSource, source_id: str) -> bool:
    event = (
        db.query(RewardEvent)
        .filter(
            RewardEvent.user_id == user.id,
            RewardEvent.source_type == source.value,
            RewardEvent.source_id == str(source_id),
        )
        .first()
    )
    if not event:
        return False
    user.xp_points = max((user.xp_points or 0) - event.xp, 0)
    wallet = get_wallet(db, user.id)
    wallet.treats = max(wallet.treats - event.treats, 0)
    apply_side_effects(
        db,
        user,
        source,
        RewardBundle(xp=event.xp, treats=event.treats, pet_xp=event.pet_xp),
        -1,
        source_id=str(source_id),
    )
    db.delete(event)
    return True


def list_reward_events(db: Session, user_id, limit: int) -> list[RewardEvent]:
    return (
        db.query(RewardEvent)
        .filter(RewardEvent.user_id == user_id)
        .order_by(RewardEvent.created_at.desc())
        .limit(limit)
        .all()
    )
