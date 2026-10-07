from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.models.notifications import NotificationCategory
from app.models.users import User
from app.schemas.notifications import (
    NotificationPreferencesResponse,
    NotificationPreferencesUpdate,
    NotificationReadUpdate,
    NotificationResponse,
    UnreadCountResponse,
)
from app.services import notifications as service

router = APIRouter(tags=["Notifications"])


@router.get("/notifications", response_model=Page[NotificationResponse])
def list_notifications(
    category: NotificationCategory | None = Query(None),
    unread_only: bool = Query(False),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return paginate(
        service.build_notifications_query(db, user.id, category, unread_only),
        transformer=lambda rows: [service.to_response(row) for row in rows],
    )


@router.get("/notifications/unread-count", response_model=UnreadCountResponse)
def get_unread_count(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    return UnreadCountResponse(count=service.unread_count(db, user.id))


@router.post("/notifications/read-all", status_code=status.HTTP_204_NO_CONTENT)
def read_all(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    service.mark_all_read(db, user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/notifications/{notification_id}", status_code=status.HTTP_204_NO_CONTENT)
def update_notification(
    notification_id: UUID,
    payload: NotificationReadUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    service.set_read(db, user.id, notification_id, payload.read)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/notifications/{notification_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_notification(
    notification_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    service.delete_notification(db, user.id, notification_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/users/me/notification-preferences", response_model=NotificationPreferencesResponse
)
def get_notification_preferences(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    prefs = service.get_preferences(db, user.id)
    db.commit()
    return prefs


@router.patch(
    "/users/me/notification-preferences", response_model=NotificationPreferencesResponse
)
def patch_notification_preferences(
    payload: NotificationPreferencesUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.update_preferences(
        db, user.id, payload.social_alerts, payload.streak_reminders
    )
