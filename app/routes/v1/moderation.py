from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, status
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from sqlalchemy.orm import Session

from app.core.dependencies import get_admin_user, get_current_user
from app.core.rate_limit import REPORTS, SOCIAL_TOGGLE, limit_user
from app.db.database import get_db
from app.models.moderation import ReportStatus
from app.models.users import User
from app.schemas.moderation import (
    BlockedUser,
    ReportCreate,
    ReportOut,
    ReportResolve,
    ReportResolveResult,
)
from app.services import blocks as blocks_service
from app.services import moderation as moderation_service

router = APIRouter(tags=["Moderation"])


@router.post(
    "/social/posts/{post_id}/report",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[limit_user(REPORTS)],
)
def report_post(
    request: ReportCreate,
    post_id: UUID = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    moderation_service.report_post(db, user, post_id, request)


@router.post(
    "/social/comments/{comment_id}/report",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[limit_user(REPORTS)],
)
def report_comment(
    request: ReportCreate,
    comment_id: UUID = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    moderation_service.report_comment(db, user, comment_id, request)


@router.post(
    "/users/{username}/report",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[limit_user(REPORTS)],
)
def report_user(
    request: ReportCreate,
    username: str = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    moderation_service.report_user(db, user, username, request)


@router.get("/users/me/blocks", response_model=Page[BlockedUser])
def list_blocked_users(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return paginate(blocks_service.build_blocked_users_query(db, user.id))


@router.post(
    "/users/{username}/block",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[limit_user(SOCIAL_TOGGLE)],
)
def block_user(
    username: str = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    blocks_service.block_user(db, user, username)


@router.delete(
    "/users/{username}/block",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[limit_user(SOCIAL_TOGGLE)],
)
def unblock_user(
    username: str = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    blocks_service.unblock_user(db, user, username)


@router.get("/admin/reports", response_model=Page[ReportOut])
def list_reports(
    report_status: ReportStatus | None = Query(ReportStatus.OPEN, alias="status"),
    db: Session = Depends(get_db),
    admin: User = Depends(get_admin_user),
):
    return paginate(
        moderation_service.build_reports_query(db, report_status),
        transformer=moderation_service.to_report_out,
    )


@router.post("/admin/reports/{report_id}/resolve", response_model=ReportResolveResult)
def resolve_report(
    request: ReportResolve,
    report_id: UUID = Path(...),
    db: Session = Depends(get_db),
    admin: User = Depends(get_admin_user),
):
    return moderation_service.resolve_report(db, admin, report_id, request.action)
