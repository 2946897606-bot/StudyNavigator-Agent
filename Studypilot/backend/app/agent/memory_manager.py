"""Memory CRUD for AgentMemory persistence."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.memory import AgentMemory


async def save_memory(
    db: AsyncSession,
    memory_type: str,
    content: str,
    importance: float = 0.5,
) -> AgentMemory:
    mem = AgentMemory(
        memory_type=memory_type,
        content=content,
        importance=importance,
    )
    db.add(mem)
    await db.commit()
    await db.refresh(mem)
    return mem


async def get_recent_memories(
    db: AsyncSession,
    memory_type: str | None = None,
    limit: int = 20,
) -> list[AgentMemory]:
    stmt = select(AgentMemory).order_by(AgentMemory.created_at.desc()).limit(limit)
    if memory_type:
        stmt = stmt.where(AgentMemory.memory_type == memory_type)
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_preferences(db: AsyncSession) -> str:
    """Reconstruct user preferences from stored preference memories."""
    stmt = (
        select(AgentMemory)
        .where(AgentMemory.memory_type == "preference")
        .order_by(AgentMemory.created_at.desc())
        .limit(10)
    )
    result = await db.execute(stmt)
    mems = result.scalars().all()
    if not mems:
        return ""
    return "；".join(m.content for m in mems)


async def compute_completion_rate(db: AsyncSession) -> float:
    """Compute task completion rate for the last 7 days."""
    from datetime import timedelta

    from sqlalchemy import func

    from app.models.study_task import StudyTask

    seven_days_ago = datetime.now(timezone.utc) - timedelta(days=7)
    total_result = await db.execute(
        select(func.count()).where(StudyTask.created_at >= seven_days_ago)
    )
    total = total_result.scalar() or 0

    completed_result = await db.execute(
        select(func.count()).where(
            StudyTask.created_at >= seven_days_ago,
            StudyTask.status == "completed",
        )
    )
    completed = completed_result.scalar() or 0

    if total == 0:
        return 0.0
    return round(completed / total, 2)
