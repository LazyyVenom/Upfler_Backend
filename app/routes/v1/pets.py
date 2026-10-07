from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.models.users import User
from app.schemas.pets import (
    AdoptRequest,
    PetActionResponse,
    PetResponse,
    PetsMeResponse,
    PetSpeciesResponse,
    RenameRequest,
)
from app.services import pets as service

router = APIRouter(prefix="/pets", tags=["Pets"])


@router.get("/species", response_model=list[PetSpeciesResponse])
def list_species(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return service.list_species(db, user)


@router.get("/me", response_model=PetsMeResponse)
def get_my_pets(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    result = service.get_me(db, user)
    db.commit()
    return result


@router.post("", response_model=PetResponse, status_code=status.HTTP_201_CREATED)
def adopt_pet(
    payload: AdoptRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    pet = service.adopt(db, user, payload)
    db.commit()
    db.refresh(pet)
    return pet


@router.post("/daily-visit", response_model=PetActionResponse)
def daily_visit(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    result = service.daily_visit(db, user)
    db.commit()
    return result


@router.patch("/{pet_id}", response_model=PetResponse)
def rename_pet(
    pet_id: UUID,
    payload: RenameRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    pet = service.rename(db, user, pet_id, payload.nickname)
    db.commit()
    db.refresh(pet)
    return pet


@router.post("/{pet_id}/primary", response_model=PetResponse)
def make_primary(
    pet_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    pet = service.set_primary(db, user, pet_id)
    db.commit()
    db.refresh(pet)
    return pet


@router.post("/{pet_id}/feed", response_model=PetActionResponse)
def feed_pet(pet_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    result = service.feed(db, user, pet_id)
    db.commit()
    return result


@router.post("/{pet_id}/interact", response_model=PetActionResponse)
def interact_pet(
    pet_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    result = service.interact(db, user, pet_id)
    db.commit()
    return result
