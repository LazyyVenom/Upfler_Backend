import random
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.pets import PetDailyVisit, PetSpecies, UserPet
from app.models.rewards import RewardSource
from app.models.users import User
from app.schemas.pets import (
    AdoptRequest,
    PetActionResponse,
    PetResponse,
    PetsMeResponse,
    PetSpeciesResponse,
)
from app.services.reward_rules import RewardBundle
from app.services.rewards import award, get_wallet, spend_treats
from app.services.treasure import has_card_unlock
from app.utils.dates import local_today

STARTER_SPECIES_ID = "fox"
STARTER_NICKNAME = "Kitsune"
STARTER_VITALITY = 70
STARTER_BOND = 10
ADOPT_COST = 3
FEED_COST = 1
FEED_XP = 50
FEED_VITALITY = 35
FEED_BOND = 2
INTERACT_XP = 15
INTERACT_BOND = 5
INTERACT_COOLDOWN = timedelta(hours=1)
INTERACT_TREAT_CHANCE = 0.25
VISIT_XP = 15
VISIT_BOND = 5
MAX_VITALITY = 100
_system_rng = random.SystemRandom()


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


def _list_pets(db: Session, user_id) -> list[UserPet]:
    return (
        db.query(UserPet)
        .filter(UserPet.user_id == user_id)
        .order_by(UserPet.unlocked_at, UserPet.id)
        .all()
    )


def _get_pet(db: Session, user_id, pet_id, lock: bool = True) -> UserPet:
    query = db.query(UserPet).filter(UserPet.id == pet_id, UserPet.user_id == user_id)
    if lock:
        query = query.with_for_update()
    pet = query.first()
    if not pet:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pet not found")
    return pet


def ensure_starter_pet(db: Session, user: User) -> None:
    if db.query(UserPet.id).filter(UserPet.user_id == user.id).first():
        return
    if award(db, user, RewardSource.STARTER_PACK, "pet_v1", RewardBundle()) is None:
        return
    db.add(
        UserPet(
            user_id=user.id,
            species_id=STARTER_SPECIES_ID,
            nickname=STARTER_NICKNAME,
            is_primary=True,
            vitality=STARTER_VITALITY,
            bond_points=STARTER_BOND,
        )
    )
    db.flush()


def _primary_pet(db: Session, user_id) -> UserPet | None:
    return (
        db.query(UserPet)
        .filter(UserPet.user_id == user_id, UserPet.is_primary.is_(True))
        .with_for_update()
        .first()
    )


def _apply_reward(pet: UserPet, source: RewardSource, pet_xp: int, sign: int) -> None:
    apply_pet_xp(pet, sign * pet_xp)
    if source == RewardSource.TASK_COMPLETE:
        pet.wisdom_points = max(pet.wisdom_points + sign, 0)
    elif source in (RewardSource.HABIT_COMPLETE, RewardSource.FOCUS_SESSION):
        pet.spirit_points = max(pet.spirit_points + sign, 0)


def apply_reward_to_primary_pet(
    db: Session, user: User, source: RewardSource, bundle: RewardBundle, sign: int
) -> UUID | None:
    if not bundle.pet_xp:
        return None
    pet = _primary_pet(db, user.id)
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


def _unlocked(db: Session, user: User, species: PetSpecies) -> bool:
    if species.starter_available:
        return True
    return bool(species.unlock_card_id) and has_card_unlock(db, user.id, species.unlock_card_id)


def list_species(db: Session, user: User) -> list[PetSpeciesResponse]:
    rows = db.query(PetSpecies).order_by(PetSpecies.sort_order, PetSpecies.id).all()
    return [
        PetSpeciesResponse(
            id=row.id,
            name=row.name,
            title=row.title,
            description=row.description,
            perk=row.perk,
            starter_available=row.starter_available,
            unlock_card_id=row.unlock_card_id,
            is_unlocked=_unlocked(db, user, row),
        )
        for row in rows
    ]


def get_me(db: Session, user: User) -> PetsMeResponse:
    ensure_starter_pet(db, user)
    treats = get_wallet(db, user.id).treats
    visited = (
        db.query(PetDailyVisit.user_id)
        .filter(
            PetDailyVisit.user_id == user.id,
            PetDailyVisit.visit_date == local_today(user.timezone),
        )
        .first()
        is not None
    )
    return PetsMeResponse(
        pets=[PetResponse.model_validate(p) for p in _list_pets(db, user.id)],
        treats=treats,
        visited_today=visited,
    )


def adopt(db: Session, user: User, payload: AdoptRequest) -> UserPet:
    ensure_starter_pet(db, user)
    species = db.get(PetSpecies, payload.species_id)
    if not species:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Species not found")
    if (
        db.query(UserPet.id)
        .filter(UserPet.user_id == user.id, UserPet.species_id == species.id)
        .first()
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "Pet already adopted")
    if payload.method == "CARDS":
        if not species.unlock_card_id or not has_card_unlock(
            db, user.id, species.unlock_card_id
        ):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Card not unlocked")
    else:
        if not species.starter_available:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Species requires cards")
        spend_treats(db, user.id, ADOPT_COST)
    pet = UserPet(
        user_id=user.id,
        species_id=species.id,
        nickname=payload.nickname or species.name,
        vitality=STARTER_VITALITY,
    )
    db.add(pet)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Pet already adopted") from None
    return pet


def rename(db: Session, user: User, pet_id, nickname: str) -> UserPet:
    pet = _get_pet(db, user.id, pet_id)
    pet.nickname = nickname
    return pet


def set_primary(db: Session, user: User, pet_id) -> UserPet:
    pets = (
        db.query(UserPet)
        .filter(UserPet.user_id == user.id)
        .order_by(UserPet.id)
        .with_for_update()
        .all()
    )
    pet = next((p for p in pets if p.id == pet_id), None)
    if not pet:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pet not found")
    db.query(UserPet).filter(UserPet.user_id == user.id).update(
        {"is_primary": False}, synchronize_session=False
    )
    db.flush()
    db.refresh(pet)
    pet.is_primary = True
    db.flush()
    return pet


def _action(db: Session, user: User, pet: UserPet, rewarded: bool, leveled_up: bool):
    return PetActionResponse(
        pet=PetResponse.model_validate(pet),
        treats=get_wallet(db, user.id).treats,
        rewarded=rewarded,
        leveled_up=leveled_up,
    )


def feed(db: Session, user: User, pet_id) -> PetActionResponse:
    get_wallet(db, user.id)
    pet = _get_pet(db, user.id, pet_id)
    if pet.vitality >= MAX_VITALITY:
        raise HTTPException(status.HTTP_409_CONFLICT, "Pet is already full")
    spend_treats(db, user.id, FEED_COST)
    leveled_up = apply_pet_xp(pet, FEED_XP)
    pet.vitality = min(pet.vitality + FEED_VITALITY, MAX_VITALITY)
    pet.bond_points += FEED_BOND
    pet.last_fed_at = datetime.now(UTC)
    db.flush()
    return _action(db, user, pet, True, leveled_up)


def interact(
    db: Session, user: User, pet_id, rng: random.Random = _system_rng
) -> PetActionResponse:
    get_wallet(db, user.id)
    pet = _get_pet(db, user.id, pet_id)
    now = datetime.now(UTC)
    if pet.last_interacted_at and now - pet.last_interacted_at < INTERACT_COOLDOWN:
        return _action(db, user, pet, False, False)
    leveled_up = apply_pet_xp(pet, INTERACT_XP)
    pet.bond_points += INTERACT_BOND
    pet.last_interacted_at = now
    if rng.random() < INTERACT_TREAT_CHANCE:
        get_wallet(db, user.id).treats += 1
    db.flush()
    return _action(db, user, pet, True, leveled_up)


def daily_visit(db: Session, user: User) -> PetActionResponse:
    ensure_starter_pet(db, user)
    get_wallet(db, user.id)
    inserted = db.execute(
        insert(PetDailyVisit)
        .values(user_id=user.id, visit_date=local_today(user.timezone))
        .on_conflict_do_nothing()
        .returning(PetDailyVisit.user_id)
    ).scalar_one_or_none()
    pet = _primary_pet(db, user.id)
    if not pet:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No primary pet")
    if inserted is None:
        return _action(db, user, pet, False, False)
    leveled_up = apply_pet_xp(pet, VISIT_XP)
    pet.bond_points += VISIT_BOND
    db.flush()
    return _action(db, user, pet, True, leveled_up)
