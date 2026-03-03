from sqlalchemy.orm import Session
from uuid import UUID
from app.models.tasks import Task
from app.utils.dates_utils import default_end_time, default_start_time


def get_user_tasks(db: Session, user_id: UUID):
    tasks = db.query(Task).filter(
        Task.user_id == user_id,
        Task.created_at >= default_start_time(),
        Task.created_at <= default_end_time(),
    )
    tasks = tasks.order_by(Task.created_at)
    return tasks
