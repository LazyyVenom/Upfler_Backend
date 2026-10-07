import random

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.rewards import RewardSource
from app.models.treasure import (
    ChestOpening,
    ChestTier,
    CollectibleCard,
    DailyChestClaim,
    UserCard,
    UserChest,
)
from app.models.users import User
from app.schemas.treasure import (
    CardResponse,
    CatalogResponse,
    ChestConfigResponse,
    TreasureMeResponse,
    TreasureStats,
)
from app.services.reward_rules import RewardBundle
from app.utils.dates import local_today

CHEST_CONFIGS = {ChestTier.WOODEN: (1, 1), ChestTier.IRON: (2, 2), ChestTier.GOLD: (3, 3)}
DAILY_TIER_WEIGHTS = {ChestTier.WOODEN: 60, ChestTier.IRON: 30, ChestTier.GOLD: 10}
STARTER_CHESTS = {ChestTier.WOODEN: 3, ChestTier.IRON: 2, ChestTier.GOLD: 1}
_system_rng = random.SystemRandom()


def grant_chest(db: Session, user_id, tier: str, count: int = 1) -> None:
    db.execute(
        insert(UserChest)
        .values(user_id=user_id, tier=tier, count=count)
        .on_conflict_do_update(
            index_elements=["user_id", "tier"], set_={"count": UserChest.count + count}
        )
    )


def ensure_starter_pack(db: Session, user: User) -> None:
    from app.services.rewards import award

    award(db, user, RewardSource.STARTER_PACK, "v1", RewardBundle())


def _roll(db: Session, category: str, rng: random.Random) -> CollectibleCard:
    pool = (
        db.query(CollectibleCard)
        .filter(CollectibleCard.category == category, CollectibleCard.is_active.is_(True))
        .order_by(CollectibleCard.id)
        .all()
    )
    if not pool:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Card catalog unavailable")
    return rng.choices(pool, weights=[card.drop_weight for card in pool], k=1)[0]


def open_chest(db: Session, user: User, tier: ChestTier, rng: random.Random | None = None):
    rng = rng or _system_rng
    ensure_starter_pack(db, user)
    chest = (
        db.query(UserChest)
        .filter(UserChest.user_id == user.id, UserChest.tier == tier.value)
        .with_for_update()
        .first()
    )
    if not chest or chest.count < 1:
        raise HTTPException(status.HTTP_409_CONFLICT, "No chest of this tier")
    chest.count -= 1
    skins, pets = CHEST_CONFIGS[tier]
    drops = []
    for category, amount in (("SKIN", skins), ("PET", pets)):
        for _ in range(amount):
            card = _roll(db, category, rng)
            owned = db.execute(
                insert(UserCard)
                .values(user_id=user.id, card_id=card.id, count=1)
                .on_conflict_do_update(
                    index_elements=["user_id", "card_id"],
                    set_={"count": UserCard.count + 1},
                )
                .returning(UserCard.count)
            ).scalar_one()
            is_new_unlock = owned == card.required_count
            if is_new_unlock:
                db.query(UserCard).filter(
                    UserCard.user_id == user.id, UserCard.card_id == card.id
                ).update({"unlocked_at": func.now()})
            drops.append({"card_id": card.id, "count": owned, "is_new_unlock": is_new_unlock})
    opening = ChestOpening(user_id=user.id, tier=tier.value, drops=drops)
    db.add(opening)
    db.flush()
    db.refresh(opening)
    return opening


def claim_daily(db: Session, user: User, rng: random.Random | None = None) -> str:
    rng = rng or _system_rng
    ensure_starter_pack(db, user)
    today = local_today(user.timezone)
    tier = rng.choices(list(DAILY_TIER_WEIGHTS), weights=list(DAILY_TIER_WEIGHTS.values()), k=1)[0]
    inserted = db.execute(
        insert(DailyChestClaim)
        .values(user_id=user.id, claim_date=today, tier=tier.value)
        .on_conflict_do_nothing()
        .returning(DailyChestClaim.tier)
    ).scalar_one_or_none()
    if inserted is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Daily chest already claimed")
    grant_chest(db, user.id, tier.value)
    return tier.value


def has_card_unlock(db: Session, user_id, card_id: str) -> bool:
    row = (
        db.query(UserCard.count, CollectibleCard.required_count)
        .join(CollectibleCard, CollectibleCard.id == UserCard.card_id)
        .filter(UserCard.user_id == user_id, UserCard.card_id == card_id)
        .first()
    )
    return bool(row and row.count >= row.required_count)


def get_catalog(db: Session) -> CatalogResponse:
    cards = (
        db.query(CollectibleCard)
        .filter(CollectibleCard.is_active.is_(True))
        .order_by(CollectibleCard.category, CollectibleCard.id)
        .all()
    )
    return CatalogResponse(
        chests=[
            ChestConfigResponse(tier=tier.value, skin_cards=skins, pet_cards=pets)
            for tier, (skins, pets) in CHEST_CONFIGS.items()
        ],
        cards=[CardResponse.model_validate(card) for card in cards],
    )


def get_progress(db: Session, user: User) -> TreasureMeResponse:
    ensure_starter_pack(db, user)
    chest_counts = {tier.value: 0 for tier in ChestTier}
    for row in db.query(UserChest).filter(UserChest.user_id == user.id).all():
        chest_counts[row.tier] = row.count
    rows = (
        db.query(UserCard.card_id, UserCard.count, CollectibleCard.required_count)
        .join(CollectibleCard, CollectibleCard.id == UserCard.card_id)
        .filter(UserCard.user_id == user.id)
        .all()
    )
    card_counts = {row.card_id: row.count for row in rows}
    unlocked = sorted(row.card_id for row in rows if row.count >= row.required_count)
    opened = (
        db.query(func.count(ChestOpening.id)).filter(ChestOpening.user_id == user.id).scalar()
    )
    claimed = (
        db.query(DailyChestClaim)
        .filter(
            DailyChestClaim.user_id == user.id,
            DailyChestClaim.claim_date == local_today(user.timezone),
        )
        .first()
    )
    return TreasureMeResponse(
        chest_counts=chest_counts,
        card_counts=card_counts,
        unlocked_card_ids=unlocked,
        stats=TreasureStats(
            total_chests_opened=opened, total_cards_collected=sum(card_counts.values())
        ),
        can_claim_daily=claimed is None,
    )


def list_openings(db: Session, user_id, limit: int) -> list[ChestOpening]:
    return (
        db.query(ChestOpening)
        .filter(ChestOpening.user_id == user_id)
        .order_by(ChestOpening.opened_at.desc())
        .limit(limit)
        .all()
    )
