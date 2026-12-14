from dataclasses import replace
from datetime import UTC, datetime, time

from fastapi import HTTPException, status
from sqlalchemy import func, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.levels import Level
from app.models.pets import UserPet
from app.models.rewards import RewardEvent, RewardSource, UserWallet
from app.models.users import User
from app.schemas.rewards import RewardSummary
from app.services.pet_perks import apply_perk
from app.services.reward_effects import apply_side_effects, revoke_pet_reward
from app.services.reward_rules import (
    DAILY_XP_CAPS,
    LEVEL_UP_BUNDLE,
    REWARD_RULES,
    RewardBundle,
)
from app.utils.dates import utc_today


def level_for(db: Session, xp: int) -> int:
    return db.query(func.max(Level.level_number)).filter(Level.required_xp <= xp).scalar() or 0


def get_wallet(db: Session, user_id) -> UserWallet:
    db.execute(insert(UserWallet).values(user_id=user_id).on_conflict_do_nothing())
    return db.query(UserWallet).filter(UserWallet.user_id == user_id).with_for_update().one()


def read_wallet(db: Session, user_id) -> int:
    treats = get_wallet(db, user_id).treats
    db.commit()
    return treats


def spend_treats(db: Session, user_id, amount: int) -> None:
    wallet = get_wallet(db, user_id)
    if wallet.treats < amount:
        raise HTTPException(status.HTTP_409_CONFLICT, "Not enough treats")
    wallet.treats -= amount


def _xp_earned_today(db: Session, user: User, source: RewardSource) -> int:
    start = datetime.combine(utc_today(), time.min, tzinfo=UTC)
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
    if remaining == 0:
        return replace(bundle, xp=0, treats=0, pet_xp=0)
    if remaining >= bundle.xp:
        return bundle
    return replace(
        bundle,
        xp=remaining,
        treats=bundle.treats * remaining // bundle.xp,
        pet_xp=bundle.pet_xp * remaining // bundle.xp,
    )


def lock_user(db: Session, user: User) -> None:
    db.flush()
    db.refresh(user, with_for_update={"key_share": True})


def _primary_species(db: Session, user: User) -> str | None:
    return (
        db.query(UserPet.species_id)
        .filter(UserPet.user_id == user.id, UserPet.is_primary.is_(True))
        .scalar()
    )


def award(
    db: Session,
    user: User,
    source: RewardSource,
    source_id: str,
    bundle: RewardBundle | None = None,
) -> RewardSummary | None:
    lock_user(db, user)
    if bundle is None:
        bundle = apply_perk(_primary_species(db, user), source, REWARD_RULES[source])
    bundle = _capped(db, user, source, bundle)
    inserted = db.execute(
        insert(RewardEvent)
        .values(
            user_id=user.id,
            source_type=source.value,
            source_id=str(source_id),
            xp=bundle.xp,
            treats=bundle.treats,
            pet_xp=bundle.pet_xp,
        )
        .on_conflict_do_nothing(constraint="reward_event_source_uc")
        .returning(RewardEvent.id)
    ).scalar_one_or_none()
    if inserted is None:
        return _reactivate(db, user, source, str(source_id))
    return _credit(db, user, source, str(source_id), inserted, bundle)


def _reactivate(
    db: Session, user: User, source: RewardSource, source_id: str
) -> RewardSummary | None:
    row = db.execute(
        update(RewardEvent)
        .where(
            RewardEvent.user_id == user.id,
            RewardEvent.source_type == source.value,
            RewardEvent.source_id == source_id,
            RewardEvent.revoked_at.is_not(None),
        )
        .values(revoked_at=None)
        .returning(RewardEvent.id, RewardEvent.xp, RewardEvent.treats, RewardEvent.pet_xp)
    ).first()
    if row is None:
        return None
    event_id, xp, treats, pet_xp = row
    return _credit(db, user, source, source_id, event_id, RewardBundle(xp, treats, pet_xp))


def _credit(
    db: Session,
    user: User,
    source: RewardSource,
    source_id: str,
    event_id,
    bundle: RewardBundle,
) -> RewardSummary:
    before = level_for(db, user.xp_points or 0)
    user.xp_points = (user.xp_points or 0) + bundle.xp
    get_wallet(db, user.id).treats += bundle.treats
    pet_id = apply_side_effects(db, user, source, bundle, 1, source_id=source_id)
    db.execute(update(RewardEvent).where(RewardEvent.id == event_id).values(pet_id=pet_id))
    after = level_for(db, user.xp_points)

    leveled_up = after > before
    if leveled_up:
        for level in range(before + 1, after + 1):
            award(db, user, RewardSource.LEVEL_UP, str(level), LEVEL_UP_BUNDLE)

    return RewardSummary(
        xp=bundle.xp,
        treats=bundle.treats,
        pet_xp=bundle.pet_xp,
        leveled_up=leveled_up,
        new_level=after if leveled_up else None,
    )


def revoke(db: Session, user: User, source: RewardSource, source_id: str) -> bool:
    lock_user(db, user)
    revoked = db.execute(
        update(RewardEvent)
        .where(
            RewardEvent.user_id == user.id,
            RewardEvent.source_type == source.value,
            RewardEvent.source_id == str(source_id),
            RewardEvent.revoked_at.is_(None),
        )
        .values(revoked_at=func.now())
        .returning(RewardEvent.xp, RewardEvent.treats, RewardEvent.pet_xp, RewardEvent.pet_id)
    ).first()
    if revoked is None:
        return False
    xp, treats, pet_xp, pet_id = revoked
    user.xp_points = max((user.xp_points or 0) - xp, 0)
    get_wallet(db, user.id).treats -= treats
    apply_side_effects(
        db,
        user,
        source,
        RewardBundle(xp=xp, treats=treats),
        -1,
        source_id=str(source_id),
    )
    revoke_pet_reward(db, user, source, pet_id, pet_xp)
    return True


def list_reward_events(db: Session, user_id, limit: int) -> list[RewardEvent]:
    return (
        db.query(RewardEvent)
        .filter(RewardEvent.user_id == user_id, RewardEvent.revoked_at.is_(None))
        .order_by(RewardEvent.created_at.desc())
        .limit(limit)
        .all()
    )
