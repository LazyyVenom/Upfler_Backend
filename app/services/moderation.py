from datetime import timedelta
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import and_, exists, func, or_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, aliased

from app.configs.config import settings
from app.core.observability import observability
from app.models.comments import PostComment
from app.models.habits.habit_loggings import HabitLogging
from app.models.moderation import Report, ReportStatus, ReportTargetType
from app.models.posts import Post
from app.models.users import AccountStatus, User
from app.schemas.moderation import ReportCreate, ReportOut, ReportResolveResult
from app.services.comment_visibility import reportable_comment_clause
from app.services.comments import remove_comment
from app.services.post_visibility import reportable_post_clause
from app.services.visibility import active_user_clause

PREVIEW_LIMIT = 280
REPORTER_MIN_ACCOUNT_AGE = timedelta(days=3)


def qualifying_reporter_clause(user=User):
    return and_(
        user.created_at <= func.now() - REPORTER_MIN_ACCOUNT_AGE,
        or_(
            exists().where(HabitLogging.user_id == user.id),
            exists().where(Post.user_id == user.id, Post.deleted_at.is_(None)),
        ),
    )


def _open_report_count(db: Session, target_type: ReportTargetType, target_id: UUID) -> int:
    return (
        db.query(func.count(func.distinct(Report.reporter_id)))
        .filter(
            Report.target_type == target_type,
            Report.target_id == target_id,
            Report.status == ReportStatus.OPEN,
        )
        .scalar()
    )


def _qualifying_report_count(db: Session, target_type: ReportTargetType, target_id: UUID) -> int:
    return (
        db.query(func.count(func.distinct(Report.reporter_id)))
        .join(User, User.id == Report.reporter_id)
        .filter(
            Report.target_type == target_type,
            Report.target_id == target_id,
            Report.status == ReportStatus.OPEN,
            qualifying_reporter_clause(),
        )
        .scalar()
    )


def _should_auto_hide(db: Session, target_type: ReportTargetType, target_id: UUID) -> bool:
    threshold = settings.AUTO_HIDE_REPORT_THRESHOLD
    return _qualifying_report_count(db, target_type, target_id) >= threshold


def _file_report(
    db: Session,
    reporter: User,
    target_type: ReportTargetType,
    target_id: UUID,
    data: ReportCreate,
) -> UUID | None:
    return db.execute(
        insert(Report)
        .values(
            reporter_id=reporter.id,
            target_type=target_type,
            target_id=target_id,
            reason=data.reason,
            details=data.details,
        )
        .on_conflict_do_nothing(constraint="report_target_uc")
        .returning(Report.id)
    ).scalar()


def _announce(
    reporter: User,
    report_id: UUID,
    target_type: ReportTargetType,
    target_id: UUID,
    data: ReportCreate,
    open_reports: int,
    auto_hidden: bool,
) -> None:
    observability.capture(
        "content_reported",
        str(reporter.id),
        {
            "report_id": str(report_id),
            "target_type": target_type.value,
            "target_id": str(target_id),
            "reason": data.reason.value,
            "has_details": data.details is not None,
            "open_reports": open_reports,
            "auto_hidden": auto_hidden,
        },
    )


def report_post(db: Session, reporter: User, post_id: UUID, data: ReportCreate) -> None:
    post = (
        db.query(Post)
        .filter(Post.id == post_id, reportable_post_clause(reporter.id))
        .with_for_update()
        .first()
    )
    if post is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Post not found")
    if post.user_id == reporter.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You can't report your own post")

    report_id = _file_report(db, reporter, ReportTargetType.POST, post.id, data)
    if report_id is None:
        db.commit()
        return
    open_reports = _open_report_count(db, ReportTargetType.POST, post.id)
    auto_hidden = _should_auto_hide(db, ReportTargetType.POST, post.id)
    if auto_hidden:
        post.hidden_at = func.now()
    db.commit()
    _announce(reporter, report_id, ReportTargetType.POST, post.id, data, open_reports, auto_hidden)


def report_comment(db: Session, reporter: User, comment_id: UUID, data: ReportCreate) -> None:
    comment = (
        db.query(PostComment)
        .filter(PostComment.id == comment_id, reportable_comment_clause(reporter.id))
        .with_for_update()
        .first()
    )
    if comment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Comment not found")
    if comment.user_id == reporter.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You can't report your own comment")

    report_id = _file_report(db, reporter, ReportTargetType.COMMENT, comment.id, data)
    if report_id is None:
        db.commit()
        return
    open_reports = _open_report_count(db, ReportTargetType.COMMENT, comment.id)
    auto_hidden = _should_auto_hide(db, ReportTargetType.COMMENT, comment.id)
    if auto_hidden:
        comment.hidden_at = func.now()
    db.commit()
    _announce(
        reporter, report_id, ReportTargetType.COMMENT, comment.id, data, open_reports, auto_hidden
    )


def report_user(db: Session, reporter: User, username: str, data: ReportCreate) -> None:
    target = db.query(User).filter(User.username == username, active_user_clause()).first()
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if target.id == reporter.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You can't report yourself")

    report_id = _file_report(db, reporter, ReportTargetType.USER, target.id, data)
    db.commit()
    if report_id is None:
        return
    open_reports = _open_report_count(db, ReportTargetType.USER, target.id)
    _announce(reporter, report_id, ReportTargetType.USER, target.id, data, open_reports, False)


def build_reports_query(db: Session, report_status: ReportStatus | None):
    reporter = aliased(User)
    target_user = aliased(User)
    post_author = aliased(User)
    comment_author = aliased(User)
    counts = (
        db.query(
            Report.target_type.label("target_type"),
            Report.target_id.label("target_id"),
            func.count(func.distinct(Report.reporter_id)).label("total"),
        )
        .group_by(Report.target_type, Report.target_id)
        .subquery()
    )
    query = (
        db.query(
            Report,
            reporter.username.label("reporter_username"),
            target_user.username.label("target_user_username"),
            Post.content.label("post_content"),
            Post.hidden_at.label("post_hidden_at"),
            post_author.username.label("post_author_username"),
            PostComment.content.label("comment_content"),
            PostComment.hidden_at.label("comment_hidden_at"),
            comment_author.username.label("comment_author_username"),
            counts.c.total.label("target_report_count"),
        )
        .outerjoin(reporter, reporter.id == Report.reporter_id)
        .outerjoin(
            target_user,
            (Report.target_type == ReportTargetType.USER) & (target_user.id == Report.target_id),
        )
        .outerjoin(
            Post, (Report.target_type == ReportTargetType.POST) & (Post.id == Report.target_id)
        )
        .outerjoin(post_author, post_author.id == Post.user_id)
        .outerjoin(
            PostComment,
            (Report.target_type == ReportTargetType.COMMENT) & (PostComment.id == Report.target_id),
        )
        .outerjoin(comment_author, comment_author.id == PostComment.user_id)
        .join(
            counts,
            (counts.c.target_type == Report.target_type) & (counts.c.target_id == Report.target_id),
        )
    )
    if report_status is not None:
        query = query.filter(Report.status == report_status)
    return query.order_by(Report.created_at.asc(), Report.id)


def to_report_out(rows) -> list[ReportOut]:
    items = []
    for row in rows:
        report = row.Report
        if report.target_type == ReportTargetType.POST:
            username, preview, hidden_at = (
                row.post_author_username,
                row.post_content,
                row.post_hidden_at,
            )
        elif report.target_type == ReportTargetType.COMMENT:
            username, preview, hidden_at = (
                row.comment_author_username,
                row.comment_content,
                row.comment_hidden_at,
            )
        else:
            username, preview, hidden_at = row.target_user_username, None, None
        items.append(
            ReportOut(
                id=report.id,
                target_type=report.target_type,
                target_id=report.target_id,
                reason=report.reason,
                details=report.details,
                status=report.status,
                created_at=report.created_at,
                resolved_at=report.resolved_at,
                reporter_username=row.reporter_username,
                target_username=username,
                target_preview=preview[:PREVIEW_LIMIT] if preview else None,
                target_hidden=hidden_at is not None,
                target_report_count=row.target_report_count,
            )
        )
    return items


def _remove_target(db: Session, report: Report) -> None:
    if report.target_type == ReportTargetType.POST:
        db.query(Post).filter(Post.id == report.target_id, Post.deleted_at.is_(None)).update(
            {Post.deleted_at: func.now()}, synchronize_session=False
        )
        return
    if report.target_type == ReportTargetType.COMMENT:
        row = (
            db.query(PostComment, Post.user_id)
            .join(Post, Post.id == PostComment.post_id)
            .filter(PostComment.id == report.target_id)
            .with_for_update(of=PostComment)
            .first()
        )
        if row is not None:
            remove_comment(db, *row)
        return
    db.query(User).filter(User.id == report.target_id).update(
        {User.account_status: AccountStatus.SUSPENDED}, synchronize_session=False
    )


def _restore_target(db: Session, report: Report) -> None:
    if report.target_type == ReportTargetType.POST:
        db.query(Post).filter(Post.id == report.target_id).update(
            {Post.hidden_at: None}, synchronize_session=False
        )
    elif report.target_type == ReportTargetType.COMMENT:
        db.query(PostComment).filter(PostComment.id == report.target_id).update(
            {PostComment.hidden_at: None}, synchronize_session=False
        )


def resolve_report(db: Session, admin: User, report_id: UUID, action: str) -> ReportResolveResult:
    report = db.query(Report).filter(Report.id == report_id).with_for_update().first()
    if report is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report not found")
    if report.status != ReportStatus.OPEN:
        raise HTTPException(status.HTTP_409_CONFLICT, "Report already resolved")

    new_status = ReportStatus.REMOVED if action == "remove" else ReportStatus.DISMISSED
    resolved = (
        db.query(Report)
        .filter(
            Report.target_type == report.target_type,
            Report.target_id == report.target_id,
            Report.status == ReportStatus.OPEN,
        )
        .update(
            {
                Report.status: new_status,
                Report.resolved_at: func.now(),
                Report.resolved_by: admin.id,
            },
            synchronize_session=False,
        )
    )
    if new_status == ReportStatus.REMOVED:
        _remove_target(db, report)
    else:
        _restore_target(db, report)
    db.commit()
    return ReportResolveResult(resolved=resolved, status=new_status)
