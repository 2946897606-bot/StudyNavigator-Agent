import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.crud.study_task import create_task, delete_task, get_task, get_tasks, update_task
from app.schemas.study_task import StudyTaskCreate, StudyTaskResponse, StudyTaskStatusUpdate, StudyTaskUpdate


async def list_tasks(
    db: AsyncSession,
    skip: int = 0,
    limit: int = 100,
    status: str | None = None,
    priority: str | None = None,
) -> list[StudyTaskResponse]:
    tasks = await get_tasks(db, skip=skip, limit=limit, status=status, priority=priority)
    return [StudyTaskResponse.model_validate(t) for t in tasks]


async def get_task_by_id(db: AsyncSession, task_id: uuid.UUID) -> StudyTaskResponse | None:
    task = await get_task(db, task_id)
    if task is None:
        return None
    return StudyTaskResponse.model_validate(task)


async def create_new_task(db: AsyncSession, data: StudyTaskCreate) -> StudyTaskResponse:
    task = await create_task(db, data)
    return StudyTaskResponse.model_validate(task)


async def update_existing_task(db: AsyncSession, task_id: uuid.UUID, data: StudyTaskUpdate) -> StudyTaskResponse | None:
    task = await get_task(db, task_id)
    if task is None:
        return None
    updated = await update_task(db, task, data)
    return StudyTaskResponse.model_validate(updated)


async def update_task_status(db: AsyncSession, task_id: uuid.UUID, data: StudyTaskStatusUpdate) -> StudyTaskResponse | None:
    task = await get_task(db, task_id)
    if task is None:
        return None
    update_data = StudyTaskUpdate(status=data.status)
    updated = await update_task(db, task, update_data)
    return StudyTaskResponse.model_validate(updated)


async def remove_task(db: AsyncSession, task_id: uuid.UUID) -> bool:
    task = await get_task(db, task_id)
    if task is None:
        return False
    await delete_task(db, task)
    return True
