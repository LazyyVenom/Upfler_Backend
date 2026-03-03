from fastapi import APIRouter, Depends, Query, HTTPException, status, Path
from datetime import datetime
from sqlalchemy.orm import Session
from app.utils.dates_utils import default_end_time, default_start_time
from app.db.database import get_db
from app.models.users import User
from app.core.dependencies import get_current_user
from app.schemas.tasks import TaskResponse, TaskCreationRequest, CompleteTaskRequest
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from app.models.tasks import Task
from uuid import UUID

router = APIRouter(prefix="/tasks", tags=["Tasks"])


@router.get("/me", response_model=Page[TaskResponse])
def get_self_tasks(
    uncompleted_only: bool = Query(False),
    start_time: datetime = Query(default_factory=default_start_time),
    end_time: datetime = Query(default_factory=default_end_time),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    tasks = db.query(Task).filter(
        Task.user_id == user.id,
        Task.created_at >= start_time,
        Task.created_at <= end_time,
    )
    if uncompleted_only:
        tasks = tasks.filter(Task.completed == False)
    tasks = tasks.order_by(Task.created_at)
    return paginate(tasks)


@router.post("", response_model=TaskResponse)
def create_task(
    request: TaskCreationRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    new_task = Task(
        user_id=user.id,
        title=request.title,
        completed=getattr(request, "completed", False),
        publishing_type=getattr(request, "publishing_type", None),
        end_time=getattr(request, "end_time", None),
    )
    db.add(new_task)
    db.commit()
    db.refresh(new_task)
    return new_task


@router.patch("/{task_id}", response_model=TaskResponse, status_code=200)
def mark_complete(
    request: CompleteTaskRequest,
    task_id: UUID = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    if task.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN)

    task.completed = request.completed
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def mark_incomplete(
    task_id: UUID = Path(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    if task.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN)

    db.delete(task)
    db.commit()
    return
