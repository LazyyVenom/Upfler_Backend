from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.models.treasure import ChestTier
from app.models.users import User
from app.schemas.treasure import (
    CatalogResponse,
    ChestOpeningResponse,
    DailyClaimResponse,
    TreasureMeResponse,
)
from app.services import treasure as service

router = APIRouter(prefix="/treasure", tags=["Treasure"])


@router.get("/catalog", response_model=CatalogResponse)
def get_catalog(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return service.get_catalog(db)


@router.get("/me", response_model=TreasureMeResponse)
def get_self_treasure(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return service.get_progress(db, user)


@router.post("/chests/{tier}/open", response_model=ChestOpeningResponse)
def open_self_chest(
    tier: ChestTier, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    return service.open_chest(db, user, tier)


@router.post("/daily-claim", response_model=DailyClaimResponse)
def claim_daily_chest(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return DailyClaimResponse(tier=service.claim_daily(db, user))


@router.get("/history", response_model=list[ChestOpeningResponse])
def get_history(
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.list_openings(db, user.id, limit)
