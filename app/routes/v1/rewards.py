from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.models.users import User
from app.schemas.rewards import RewardEventResponse, WalletResponse
from app.services.rewards import get_wallet, list_reward_events

router = APIRouter(tags=["Rewards"])


@router.get("/wallet/me", response_model=WalletResponse)
def get_self_wallet(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    wallet = get_wallet(db, user.id)
    db.commit()
    return WalletResponse(treats=wallet.treats)


@router.get("/rewards/me", response_model=list[RewardEventResponse])
def get_self_rewards(
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return list_reward_events(db, user.id, limit)
