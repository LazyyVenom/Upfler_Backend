from datetime import datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Query, Session

from app.models.tasks import Task
from app.schemas.tasks import TaskCreationRequest
from app.utils.dates import default_end_time, default_start_time


def get_user_tasks(
    db: Session,
    user_id: UUID,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    uncompleted_only: bool = False,
) -> Query:
    tasks = db.query(Task).filter(
        Task.user_id == user_id,
        Task.created_at >= (start_time or default_start_time()),
        Task.created_at <= (end_time or default_end_time()),
    )
    if uncompleted_only:
        tasks = tasks.filter(Task.completed.is_(False))
    return tasks.order_by(Task.created_at)


def create_task(db: Session, user_id: UUID, request: TaskCreationRequest) -> Task:
    task = Task(
        user_id=user_id,
        title=request.title,
        completed=request.completed,
        publishing_type=request.publishing_type,
        end_time=request.end_time,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def get_owned_task(db: Session, user_id: UUID, task_id: UUID) -> Task:
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    if task.user_id != user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not your task")
    return task


def set_task_completion(db: Session, user_id: UUID, task_id: UUID, completed: bool) -> Task:
    task = get_owned_task(db, user_id, task_id)
    task.completed = completed
    db.commit()
    db.refresh(task)
    return task


def delete_task(db: Session, user_id: UUID, task_id: UUID) -> None:
    db.delete(get_owned_task(db, user_id, task_id))
    db.commit()
