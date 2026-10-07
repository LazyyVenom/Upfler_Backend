from sqlalchemy import Column, DateTime, ForeignKey, Uuid, text

from app.db.database import Base


class HabitLogRequest(Base):
    __tablename__ = "habit_log_requests"

    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    client_request_id = Column(Uuid, primary_key=True)
    log_id = Column(
        ForeignKey("habit_loggings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
