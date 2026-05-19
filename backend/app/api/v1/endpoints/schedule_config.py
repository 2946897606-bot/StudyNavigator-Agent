"""CRUD endpoint for agent schedule configuration."""

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.models.schedule_config import AgentSchedule

router = APIRouter(tags=["schedule-config"])
logger = logging.getLogger("studypilot.schedule_config")


class ScheduleConfigCreate(BaseModel):
    schedule_type: str = Field(default="daily_plan", description="daily_plan / deadline_check")
    cron_expression: str = Field(..., description="cron expression, e.g. '30 8 * * *'")
    target_email: str = Field(..., description="target email address")
    enabled: bool = Field(default=True)


class ScheduleConfigResponse(BaseModel):
    id: str
    schedule_type: str
    cron_expression: str
    target_email: str
    enabled: bool
    created_at: str
    updated_at: str


def _to_response(s: AgentSchedule) -> ScheduleConfigResponse:
    return ScheduleConfigResponse(
        id=str(s.id),
        schedule_type=s.schedule_type,
        cron_expression=s.cron_expression,
        target_email=s.target_email,
        enabled=s.enabled,
        created_at=s.created_at.isoformat() if s.created_at else "",
        updated_at=s.updated_at.isoformat() if s.updated_at else "",
    )


@router.post("/schedule-config", response_model=ScheduleConfigResponse)
async def upsert_schedule_config(
    body: ScheduleConfigCreate,
    db: AsyncSession = Depends(get_db),
) -> ScheduleConfigResponse:
    """Create or update a schedule configuration. Upserts by schedule_type + target_email."""
    result = await db.execute(
        select(AgentSchedule)
        .where(AgentSchedule.schedule_type == body.schedule_type)
        .where(AgentSchedule.target_email == body.target_email)
    )
    existing = result.scalars().first()

    if existing:
        existing.cron_expression = body.cron_expression
        existing.enabled = body.enabled
        existing.updated_at = datetime.now(timezone.utc)
        await db.flush()
        return _to_response(existing)

    schedule = AgentSchedule(
        schedule_type=body.schedule_type,
        cron_expression=body.cron_expression,
        target_email=body.target_email,
        enabled=body.enabled,
    )
    db.add(schedule)
    await db.flush()
    return _to_response(schedule)


@router.get("/schedule-config", response_model=list[ScheduleConfigResponse])
async def list_schedule_configs(
    schedule_type: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> list[ScheduleConfigResponse]:
    """List all schedule configurations, optionally filtered by type."""
    stmt = select(AgentSchedule)
    if schedule_type:
        stmt = stmt.where(AgentSchedule.schedule_type == schedule_type)
    result = await db.execute(stmt.order_by(AgentSchedule.created_at))
    return [_to_response(s) for s in result.scalars().all()]


@router.delete("/schedule-config/{schedule_id}")
async def delete_schedule_config(
    schedule_id: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Delete a schedule configuration."""
    result = await db.execute(
        select(AgentSchedule).where(AgentSchedule.id == schedule_id)
    )
    schedule = result.scalars().first()
    if not schedule:
        raise HTTPException(status_code=404, detail="配置不存在")
    await db.delete(schedule)
    await db.flush()
    return {"message": "已删除"}
