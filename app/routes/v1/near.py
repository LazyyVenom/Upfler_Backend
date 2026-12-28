from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.core.rate_limit import (
    NEAR_CITY_CHANGE,
    NEAR_CITY_SEARCH,
    NEAR_LIST,
    NEAR_SETUP,
    limit_user,
    limiter,
)
from app.db.database import get_db
from app.models.users import User
from app.schemas.near import (
    CityOut,
    NearHabitCount,
    NearPeople,
    NearSettings,
    NearSettingsUpdate,
)
from app.services import near as near_service

router = APIRouter(prefix="/near", tags=["Near you"])


@router.get("/me", response_model=NearSettings)
def get_near_settings(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return near_service.get_settings(db, user)


@router.put("/me", response_model=NearSettings, dependencies=[limit_user(NEAR_SETUP)])
def turn_on_near(
    data: NearSettingsUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if near_service.is_city_change(db, user, data.city_id):
        limiter.hit(NEAR_CITY_CHANGE, str(user.id))
    return near_service.turn_on(db, user, data)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def turn_off_near(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    near_service.turn_off(db, user)


@router.get("/cities", response_model=list[CityOut], dependencies=[limit_user(NEAR_CITY_SEARCH)])
def search_cities(
    query: str = Query("", max_length=80),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return near_service.search_cities(db, user, query)


@router.get("/people", response_model=NearPeople, dependencies=[limit_user(NEAR_LIST)])
def list_people(
    habit_id: UUID | None = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return near_service.list_people(db, user, habit_id)


@router.get(
    "/habits/{template_id}",
    response_model=NearHabitCount,
    dependencies=[limit_user(NEAR_LIST)],
)
def count_for_habit(
    template_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return near_service.count_for_habit(db, user, template_id)
