from datetime import datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Query, Session

from app.models.rewards import RewardSource
from app.models.tasks import Task
from app.models.users import User
from app.schemas.rewards import RewardSummary
from app.schemas.tasks import TaskCreationRequest, TaskStatsResponse, TaskUpdateRequest
from app.services.rewards import award, revoke
from app.utils.dates import default_end_time, default_start_time


def get_user_tasks(
    db: Session,
    user_id: UUID,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    uncompleted_only: bool = False,
) -> Query:
    tasks = db.query(Task).filter(Task.user_id == user_id)
    if start_time is None and end_time is None:
        tasks = tasks.filter(
            or_(Task.completed.is_(False), Task.created_at >= default_start_time()),
            Task.created_at <= default_end_time(),
        )
    else:
        tasks = tasks.filter(
            Task.created_at >= (start_time or default_start_time()),
            Task.created_at <= (end_time or default_end_time()),
        )
    if uncompleted_only:
        tasks = tasks.filter(Task.completed.is_(False))
    return tasks.order_by(Task.created_at)


def create_task(
    db: Session, user: User, request: TaskCreationRequest
) -> tuple[Task, RewardSummary | None]:
    task = Task(
        user_id=user.id,
        title=request.title,
        completed=request.completed,
        publishing_type=request.publishing_type,
        end_time=request.end_time,
    )
    rewards = None
    if task.completed:
        task.completed_at = func.now()
    db.add(task)
    db.flush()
    if task.completed:
        rewards = award(db, user, RewardSource.TASK_COMPLETE, str(task.id))
    db.commit()
    db.refresh(task)
    return task, rewards


def get_owned_task(db: Session, user_id: UUID, task_id: UUID) -> Task:
    task = (
        db.query(Task).filter(Task.id == task_id, Task.user_id == user_id).with_for_update().first()
    )
    if not task:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    return task


def update_task(
    db: Session, user: User, task_id: UUID, request: TaskUpdateRequest
) -> tuple[Task, RewardSummary | None]:
    task = get_owned_task(db, user.id, task_id)
    if request.title is not None:
        task.title = request.title
    if "end_time" in request.model_fields_set:
        task.end_time = request.end_time
    if request.publishing_type is not None:
        task.publishing_type = request.publishing_type
    rewards = None
    if request.completed is True and not task.completed:
        task.completed = True
        task.completed_at = func.now()
        rewards = award(db, user, RewardSource.TASK_COMPLETE, str(task.id))
    elif request.completed is False and task.completed:
        task.completed = False
        task.completed_at = None
        revoke(db, user, RewardSource.TASK_COMPLETE, str(task.id))
    db.commit()
    db.refresh(task)
    return task, rewards


def delete_task(db: Session, user: User, task_id: UUID) -> None:
    task = get_owned_task(db, user.id, task_id)
    revoke(db, user, RewardSource.TASK_COMPLETE, str(task.id))
    db.delete(task)
    db.commit()


def get_task_stats(db: Session, user_id: UUID) -> TaskStatsResponse:
    completed_total, open_total = (
        db.query(
            func.count(Task.id).filter(Task.completed.is_(True)),
            func.count(Task.id).filter(Task.completed.is_(False)),
        )
        .filter(Task.user_id == user_id)
        .one()
    )
    return TaskStatsResponse(completed_total=completed_total, open_total=open_total)
