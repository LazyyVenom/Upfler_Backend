from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, status
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, is_watch_request
from app.db.database import get_db
from app.models.users import User
from app.schemas.tasks import (
    TaskCreationRequest,
    TaskResponse,
    TaskStatsResponse,
    TaskUpdateRequest,
)
from app.services import tasks as tasks_service
from app.services import watch_events

router = APIRouter(prefix="/tasks", tags=["Tasks"])


@router.get("/me", response_model=Page[TaskResponse])
def get_self_tasks(
    uncompleted_only: bool = Query(False),
    start_time: datetime | None = Query(None),
    end_time: datetime | None = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return paginate(
        tasks_service.get_user_tasks(db, user.id, start_time, end_time, uncompleted_only)
    )


@router.get("/me/stats", response_model=TaskStatsResponse)
def get_self_task_stats(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return tasks_service.get_task_stats(db, user.id)


@router.post("", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
def create_task(
    request: TaskCreationRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    watch: bool = Depends(is_watch_request),
):
    task, rewards = tasks_service.create_task(db, user, request)
    if watch:
        watch_events.task_created(user, task)
    response = TaskResponse.model_validate(task, from_attributes=True)
    response.rewards = rewards
    return response


@router.patch("/{task_id}", response_model=TaskResponse)
def update_task(
    request: TaskUpdateRequest,
    task_id: UUID = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    watch: bool = Depends(is_watch_request),
):
    was_completed = watch_events.task_completion_state(db, user, task_id) if watch else None
    task, rewards = tasks_service.update_task(db, user, task_id, request)
    if watch and was_completed is False and task.completed:
        watch_events.task_completed(user, task)
    response = TaskResponse.model_validate(task, from_attributes=True)
    response.rewards = rewards
    return response


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(
    task_id: UUID = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    tasks_service.delete_task(db, user, task_id)
