from uuid import UUID

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.notifications import NotificationType
from app.models.pets import UserPet
from app.models.rewards import RewardSource
from app.models.treasure import ChestTier, UserChest
from app.models.users import User
from app.services.notifications import notify
from app.services.reward_rules import RewardBundle

STARTER_CHESTS = {ChestTier.WOODEN: 3, ChestTier.IRON: 2, ChestTier.GOLD: 1}


def grant_chest(db: Session, user_id, tier: str, count: int = 1) -> None:
    db.execute(
        insert(UserChest)
        .values(user_id=user_id, tier=tier, count=count)
        .on_conflict_do_update(
            index_elements=["user_id", "tier"], set_={"count": UserChest.count + count}
        )
    )


def pet_level_threshold(level: int) -> int:
    return 100 + (level - 1) * 60


def apply_pet_xp(pet: UserPet, amount: int) -> bool:
    if amount < 0:
        total = pet.xp + amount
        while total < 0 and pet.level > 1:
            pet.level -= 1
            total += pet_level_threshold(pet.level)
        pet.xp = max(total, 0)
        return False
    pet.xp += amount
    leveled_up = False
    while pet.xp >= pet_level_threshold(pet.level):
        pet.xp -= pet_level_threshold(pet.level)
        pet.level += 1
        leveled_up = True
    return leveled_up


def primary_pet(db: Session, user_id) -> UserPet | None:
    return (
        db.query(UserPet)
        .filter(UserPet.user_id == user_id, UserPet.is_primary.is_(True))
        .with_for_update()
        .first()
    )


def _apply_reward(pet: UserPet, source: RewardSource, pet_xp: int, sign: int) -> None:
    apply_pet_xp(pet, sign * pet_xp)
    if source in (RewardSource.TASK_COMPLETE, RewardSource.LEARNING_CREATE):
        pet.wisdom_points = max(pet.wisdom_points + sign, 0)
    elif source in (RewardSource.HABIT_COMPLETE, RewardSource.FOCUS_SESSION):
        pet.spirit_points = max(pet.spirit_points + sign, 0)


def apply_reward_to_primary_pet(
    db: Session, user: User, source: RewardSource, bundle: RewardBundle, sign: int
) -> UUID | None:
    if not bundle.pet_xp:
        return None
    pet = primary_pet(db, user.id)
    if not pet:
        return None
    _apply_reward(pet, source, bundle.pet_xp, sign)
    return pet.id


def revoke_pet_reward(
    db: Session, user: User, source: RewardSource, pet_id: UUID | None, pet_xp: int
) -> None:
    if not pet_xp or pet_id is None:
        return
    pet = (
        db.query(UserPet)
        .filter(UserPet.id == pet_id, UserPet.user_id == user.id)
        .with_for_update()
        .first()
    )
    if pet:
        _apply_reward(pet, source, pet_xp, -1)


def apply_side_effects(
    db: Session,
    user: User,
    source: RewardSource,
    bundle: RewardBundle,
    sign: int,
    source_id: str | None = None,
) -> UUID | None:
    pet_id = None
    if sign > 0 and source == RewardSource.STARTER_PACK and source_id == "v1":
        for tier, count in STARTER_CHESTS.items():
            grant_chest(db, user.id, tier.value, count)
    if sign > 0 and bundle.chest_tier:
        grant_chest(db, user.id, bundle.chest_tier)
    if bundle.pet_xp:
        pet_id = apply_reward_to_primary_pet(db, user, source, bundle, sign)
    if sign > 0 and source == RewardSource.LEVEL_UP:
        notify(
            db,
            user.id,
            NotificationType.LEVEL_UP,
            entity_id=source_id,
            payload={"level": int(source_id)},
        )
    return pet_id
