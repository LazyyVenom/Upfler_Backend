import random
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.pets import PetDailyVisit, PetSpecies, UserPet
from app.models.users import User
from app.schemas.pets import (
    AdoptRequest,
    PetActionResponse,
    PetQuoteResponse,
    PetResponse,
    PetsMeResponse,
    PetSpeciesResponse,
    QuotePetResponse,
)
from app.schemas.quotes import QuoteResponse
from app.services.avatars import get_user_level
from app.services.pet_perks import bond_bonus
from app.services.quotes import get_daily_quote
from app.services.reward_effects import apply_pet_xp, primary_pet
from app.services.rewards import get_wallet, lock_user, spend_treats
from app.utils.dates import utc_today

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
VITALITY_DECAY_PER_HOUR = 2
_system_rng = random.SystemRandom()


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
    lock_user(db, user)
    if db.query(UserPet.id).filter(UserPet.user_id == user.id).first():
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


def current_vitality(pet: UserPet, now: datetime | None = None) -> int:
    since = pet.last_fed_at or pet.unlocked_at
    if since is None:
        return pet.vitality
    elapsed_hours = int(max(((now or datetime.now(UTC)) - since).total_seconds(), 0) // 3600)
    return max(pet.vitality - elapsed_hours * VITALITY_DECAY_PER_HOUR, 0)


def pet_response(pet: UserPet) -> PetResponse:
    response = PetResponse.model_validate(pet)
    response.vitality = current_vitality(pet)
    return response


def _is_species_unlocked(species: PetSpecies, level: int) -> bool:
    if species.starter_available:
        return True
    return species.unlock_level is not None and level >= species.unlock_level


def list_species(db: Session, user: User) -> list[PetSpeciesResponse]:
    rows = db.query(PetSpecies).order_by(PetSpecies.sort_order, PetSpecies.id).all()
    level = get_user_level(db, user)
    owned = {
        row.species_id for row in db.query(UserPet.species_id).filter(UserPet.user_id == user.id)
    }
    return [
        PetSpeciesResponse(
            id=row.id,
            name=row.name,
            title=row.title,
            description=row.description,
            perk=row.perk,
            starter_available=row.starter_available,
            unlock_level=row.unlock_level,
            is_unlocked=row.id in owned or _is_species_unlocked(row, level),
        )
        for row in rows
    ]


def _quote_response(db: Session, user: User) -> QuoteResponse | None:
    quote = get_daily_quote(db, user)
    return QuoteResponse.model_validate(quote) if quote else None


def get_me(db: Session, user: User) -> PetsMeResponse:
    ensure_starter_pet(db, user)
    treats = get_wallet(db, user.id).treats
    visited = (
        db.query(PetDailyVisit.user_id)
        .filter(
            PetDailyVisit.user_id == user.id,
            PetDailyVisit.visit_date == utc_today(),
        )
        .first()
        is not None
    )
    response = PetsMeResponse(
        pets=[pet_response(p) for p in _list_pets(db, user.id)],
        treats=treats,
        visited_today=visited,
        quote=_quote_response(db, user),
    )
    db.commit()
    return response


def get_quote(db: Session, user: User) -> PetQuoteResponse:
    ensure_starter_pet(db, user)
    quote = _quote_response(db, user)
    pet = next((p for p in _list_pets(db, user.id) if p.is_primary), None)
    response = PetQuoteResponse(
        quote=quote,
        pet=QuotePetResponse.model_validate(pet) if pet else None,
    )
    db.commit()
    return response


def adopt(db: Session, user: User, payload: AdoptRequest) -> PetResponse:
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
    if not _is_species_unlocked(species, get_user_level(db, user)):
        if species.unlock_level is None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Species not available")
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, f"Reach level {species.unlock_level} to adopt"
        )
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
    return _committed(db, pet)


def rename(db: Session, user: User, pet_id, nickname: str) -> PetResponse:
    pet = _get_pet(db, user.id, pet_id)
    pet.nickname = nickname
    return _committed(db, pet)


def set_primary(db: Session, user: User, pet_id) -> PetResponse:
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
    return _committed(db, pet)


def _committed(db: Session, pet: UserPet) -> PetResponse:
    db.commit()
    db.refresh(pet)
    return pet_response(pet)


def _action(db: Session, user: User, pet: UserPet, rewarded: bool, leveled_up: bool):
    db.flush()
    response = PetActionResponse(
        pet=pet_response(pet),
        treats=get_wallet(db, user.id).treats,
        rewarded=rewarded,
        leveled_up=leveled_up,
    )
    db.commit()
    return response


def feed(db: Session, user: User, pet_id) -> PetActionResponse:
    get_wallet(db, user.id)
    pet = _get_pet(db, user.id, pet_id)
    now = datetime.now(UTC)
    vitality = current_vitality(pet, now)
    if vitality >= MAX_VITALITY:
        raise HTTPException(status.HTTP_409_CONFLICT, "Pet is already full")
    spend_treats(db, user.id, FEED_COST)
    leveled_up = apply_pet_xp(pet, FEED_XP)
    pet.vitality = min(vitality + FEED_VITALITY, MAX_VITALITY)
    pet.bond_points += FEED_BOND + bond_bonus(pet.species_id)
    pet.last_fed_at = now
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
    pet.bond_points += INTERACT_BOND + bond_bonus(pet.species_id)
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
        .values(user_id=user.id, visit_date=utc_today())
        .on_conflict_do_nothing()
        .returning(PetDailyVisit.user_id)
    ).scalar_one_or_none()
    pet = primary_pet(db, user.id)
    if not pet:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No primary pet")
    if inserted is None:
        return _action(db, user, pet, False, False)
    leveled_up = apply_pet_xp(pet, VISIT_XP)
    pet.bond_points += VISIT_BOND + bond_bonus(pet.species_id)
    db.flush()
    return _action(db, user, pet, True, leveled_up)
