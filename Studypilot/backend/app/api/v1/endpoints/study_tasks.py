import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.schemas.study_task import StudyTaskCreate, StudyTaskResponse, StudyTaskStatusUpdate, StudyTaskUpdate
from app.services import study_task as task_service

router = APIRouter()


@router.get("/", response_model=list[StudyTaskResponse])
async def list_tasks(
    skip: int = 0,
    limit: int = 100,
    status_filter: str | None = Query(None, alias="status"),
    priority: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    return await task_service.list_tasks(db, skip=skip, limit=limit, status=status_filter, priority=priority)


@router.get("/{task_id}", response_model=StudyTaskResponse)
async def get_task(task_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    task = await task_service.get_task_by_id(db, task_id)
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    return task


@router.post("/", response_model=StudyTaskResponse, status_code=status.HTTP_201_CREATED)
async def create_task(data: StudyTaskCreate, db: AsyncSession = Depends(get_db)):
    return await task_service.create_new_task(db, data)


@router.patch("/{task_id}", response_model=StudyTaskResponse)
async def update_task(task_id: uuid.UUID, data: StudyTaskUpdate, db: AsyncSession = Depends(get_db)):
    task = await task_service.update_existing_task(db, task_id, data)
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    return task


@router.patch("/{task_id}/status", response_model=StudyTaskResponse)
async def update_task_status(task_id: uuid.UUID, data: StudyTaskStatusUpdate, db: AsyncSession = Depends(get_db)):
    task = await task_service.update_task_status(db, task_id, data)
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    return task


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(task_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    deleted = await task_service.remove_task(db, task_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
