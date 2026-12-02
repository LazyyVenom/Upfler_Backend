from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.models.users import User
from app.schemas.pets import (
    AdoptRequest,
    PetActionResponse,
    PetQuoteResponse,
    PetResponse,
    PetsMeResponse,
    PetSpeciesResponse,
    RenameRequest,
)
from app.services import pets as service

router = APIRouter(prefix="/pets", tags=["Pets"])


@router.get(
    "/species",
    response_model=list[PetSpeciesResponse],
    dependencies=[Depends(get_current_user)],
)
def list_species(db: Session = Depends(get_db)):
    return service.list_species(db)


@router.get("/me", response_model=PetsMeResponse)
def get_my_pets(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return service.get_me(db, user)


@router.get("/quote", response_model=PetQuoteResponse)
def get_daily_quote(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return service.get_quote(db, user)


@router.post("", response_model=PetResponse, status_code=status.HTTP_201_CREATED)
def adopt_pet(
    payload: AdoptRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    return service.adopt(db, user, payload)


@router.post("/daily-visit", response_model=PetActionResponse)
def daily_visit(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return service.daily_visit(db, user)


@router.patch("/{pet_id}", response_model=PetResponse)
def rename_pet(
    pet_id: UUID,
    payload: RenameRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.rename(db, user, pet_id, payload.nickname)


@router.post("/{pet_id}/primary", response_model=PetResponse)
def make_primary(
    pet_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    return service.set_primary(db, user, pet_id)


@router.post("/{pet_id}/feed", response_model=PetActionResponse)
def feed_pet(pet_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return service.feed(db, user, pet_id)


@router.post("/{pet_id}/interact", response_model=PetActionResponse)
def interact_pet(
    pet_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    return service.interact(db, user, pet_id)
