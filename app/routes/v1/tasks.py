from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, status
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.models.users import User
from app.schemas.tasks import CompleteTaskRequest, TaskCreationRequest, TaskResponse
from app.services import tasks as tasks_service
from app.utils.dates import default_end_time, default_start_time

router = APIRouter(prefix="/tasks", tags=["Tasks"])


@router.get("/me", response_model=Page[TaskResponse])
def get_self_tasks(
    uncompleted_only: bool = Query(False),
    start_time: datetime = Query(default_factory=default_start_time),
    end_time: datetime = Query(default_factory=default_end_time),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return paginate(
        tasks_service.get_user_tasks(
            db, user.id, start_time, end_time, uncompleted_only
        )
    )


@router.post("", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
def create_task(
    request: TaskCreationRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return tasks_service.create_task(db, user.id, request)


@router.patch("/{task_id}", response_model=TaskResponse)
def mark_complete(
    request: CompleteTaskRequest,
    task_id: UUID = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return tasks_service.set_task_completion(db, user.id, task_id, request.completed)


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(
    task_id: UUID = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    tasks_service.delete_task(db, user.id, task_id)
