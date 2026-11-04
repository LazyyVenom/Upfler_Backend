from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    String,
    Text,
    Uuid,
    func,
    text,
)

from app.db.database import Base
from app.models.enums import PublishingType


class TrackerUnit(Base):
    __tablename__ = "tracker_units"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    label = Column(String(40), nullable=False)
    value = Column(String(16), nullable=False)
    position = Column(String(8), nullable=False, server_default="suffix")
    category = Column(String(32), nullable=False, server_default="custom")
    is_system = Column(Boolean, nullable=False, server_default="false", default=False)

    __table_args__ = (
        CheckConstraint("position IN ('prefix', 'suffix')", name="tracker_unit_position"),
    )


class ProgressTracker(Base):
    __tablename__ = "progress_trackers"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(120), nullable=False)
    current_value = Column(Float, nullable=False, server_default="0", default=0)
    target_value = Column(Float, nullable=False)
    unit_label = Column(String(16), nullable=True)
    unit_position = Column(String(8), nullable=False, server_default="suffix")
    step = Column(Float, nullable=False, server_default="1", default=1)
    color_theme = Column(String(24), nullable=True)
    publishing_type = Column(
        Enum(PublishingType),
        nullable=False,
        default=PublishingType.PRIVATE,
        server_default=PublishingType.PRIVATE.name,
    )
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"), onupdate=func.now())

    __table_args__ = (
        CheckConstraint("target_value > 0", name="tracker_target_positive"),
        CheckConstraint("step > 0", name="tracker_step_positive"),
        CheckConstraint("abs(current_value) < 'Infinity'::float8", name="tracker_current_finite"),
        CheckConstraint("abs(target_value) < 'Infinity'::float8", name="tracker_target_finite"),
        CheckConstraint("abs(step) < 'Infinity'::float8", name="tracker_step_finite"),
    )


class ProgressTrackerEntry(Base):
    __tablename__ = "progress_tracker_entries"

    id = Column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))
    tracker_id = Column(
        ForeignKey("progress_trackers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    amount = Column(Float, nullable=False)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (
        CheckConstraint("abs(amount) < 'Infinity'::float8", name="tracker_entry_amount_finite"),
    )
