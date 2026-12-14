from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, get_optional_current_user
from app.core.rate_limit import LEARNINGS, limit_user
from app.db.database import get_db
from app.models.users import User
from app.schemas.learnings import (
    LearningCategoriesResponse,
    LearningCreate,
    LearningDetailResponse,
    LearningListResponse,
    LearningResponse,
    LearningUpdate,
)
from app.services import learnings as learnings_service

router = APIRouter(prefix="/learnings", tags=["Learnings"])


@router.get("", response_model=LearningListResponse)
def get_user_learnings(
    page: int = Query(1, ge=1),
    size: int = Query(100, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    items, total = learnings_service.get_user_learnings(db, user.id, page, size)
    return LearningListResponse(
        items=[LearningResponse.model_validate(item) for item in items],
        total=total,
    )


@router.get("/me/categories", response_model=LearningCategoriesResponse)
def get_my_learning_categories(
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return LearningCategoriesResponse(
        items=learnings_service.get_user_learning_categories(db, user.id, limit)
    )


@router.get("/{learning_id}", response_model=LearningDetailResponse)
def get_learning(
    learning_id: UUID = Path(...),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_current_user),
):
    return learnings_service.get_learning_detail(db, learning_id, user)


@router.post(
    "",
    response_model=LearningResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[limit_user(LEARNINGS)],
)
def create_learning(
    request: LearningCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    learning, rewards = learnings_service.create_learning(db, user, request)
    response = LearningResponse.model_validate(learning)
    response.rewards = rewards
    return response


@router.patch("/{learning_id}", response_model=LearningResponse)
def update_learning(
    request: LearningUpdate,
    learning_id: UUID = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    learning = learnings_service.update_learning(db, user, learning_id, request)
    return LearningResponse.model_validate(learning)


@router.delete("/{learning_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_learning(
    learning_id: UUID = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    learnings_service.delete_learning(db, user, learning_id)
