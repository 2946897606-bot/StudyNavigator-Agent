import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.study_task import StudyTask
from app.schemas.study_task import StudyTaskCreate, StudyTaskUpdate


async def get_tasks(
    db: AsyncSession,
    skip: int = 0,
    limit: int = 100,
    status: str | None = None,
    priority: str | None = None,
) -> list[StudyTask]:
    stmt = select(StudyTask).order_by(StudyTask.created_at.desc())
    if status:
        stmt = stmt.where(StudyTask.status == status)
    if priority:
        stmt = stmt.where(StudyTask.priority == priority)
    stmt = stmt.offset(skip).limit(limit)
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_task(db: AsyncSession, task_id: uuid.UUID) -> StudyTask | None:
    result = await db.execute(select(StudyTask).where(StudyTask.id == task_id))
    return result.scalar_one_or_none()


async def create_task(db: AsyncSession, data: StudyTaskCreate) -> StudyTask:
    task = StudyTask(
        title=data.title,
        description=data.description,
        status=data.status,
        priority=data.priority,
        due_date=data.due_date,
    )
    db.add(task)
    await db.flush()
    await db.refresh(task)
    return task


async def update_task(db: AsyncSession, task: StudyTask, data: StudyTaskUpdate) -> StudyTask:
    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(task, key, value)
    await db.flush()
    await db.refresh(task)
    return task


async def delete_task(db: AsyncSession, task: StudyTask) -> None:
    await db.delete(task)
    await db.flush()
