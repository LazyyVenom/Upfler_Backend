import enum

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)

from app.db.database import Base


class ReportTargetType(enum.Enum):
    POST = "POST"
    USER = "USER"
    COMMENT = "COMMENT"


class ReportReason(enum.Enum):
    SPAM = "SPAM"
    HARASSMENT = "HARASSMENT"
    HATE = "HATE"
    SEXUAL = "SEXUAL"
    VIOLENCE = "VIOLENCE"
    SELF_HARM = "SELF_HARM"
    OTHER = "OTHER"


class ReportStatus(enum.Enum):
    OPEN = "OPEN"
    REMOVED = "REMOVED"
    DISMISSED = "DISMISSED"


class Report(Base):
    __tablename__ = "reports"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))
    reporter_id = Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    target_type = Column(Enum(ReportTargetType), nullable=False)
    target_id = Column(Uuid, nullable=False)
    reason = Column(Enum(ReportReason), nullable=False)
    details = Column(Text, nullable=True)
    status = Column(
        Enum(ReportStatus), nullable=False, default=ReportStatus.OPEN, server_default="OPEN"
    )
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    resolved_by = Column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    __table_args__ = (
        UniqueConstraint("reporter_id", "target_type", "target_id", name="report_target_uc"),
        Index("ix_reports_target", "target_type", "target_id"),
        Index("ix_reports_status_created", "status", "created_at"),
    )


class Block(Base):
    __tablename__ = "blocks"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))
    blocker_id = Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    blocked_id = Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (
        UniqueConstraint("blocker_id", "blocked_id", name="block_pair_uc"),
        CheckConstraint("blocker_id <> blocked_id", name="block_not_self"),
    )
