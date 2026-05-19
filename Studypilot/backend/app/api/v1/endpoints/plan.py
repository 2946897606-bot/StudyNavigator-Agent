import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.models.assignment import Assignment
from app.models.schedule import CourseSchedule
from app.schemas.plan import PlanRequest, PlanResponse
from app.services.deepseek import DeepSeekError, deepseek_chat
from app.services.prompts import build_plan_generation_messages

router = APIRouter()


async def _get_schedule_dicts(db: AsyncSession) -> list[dict]:
    result = await db.execute(select(CourseSchedule).order_by(CourseSchedule.day_of_week, CourseSchedule.start_time))
    schedules = result.scalars().all()
    return [
        {
            "course_name": s.course_name,
            "day_of_week": s.day_of_week,
            "start_time": str(s.start_time),
            "end_time": str(s.end_time),
            "weeks": s.weeks,
            "classroom": s.classroom,
        }
        for s in schedules
    ]


async def _get_assignment_dicts(db: AsyncSession) -> list[dict]:
    result = await db.execute(
        select(Assignment).where(
            Assignment.status.notin_(["completed", "archived"])
        ).order_by(Assignment.due_date.nulls_last())
    )
    assignments = result.scalars().all()
    return [
        {
            "course_name": a.course_name,
            "title": a.title,
            "description": a.description,
            "due_date": a.due_date.isoformat() if a.due_date else None,
        }
        for a in assignments
    ]


@router.post("/generate-plan", response_model=PlanResponse)
async def generate_plan(body: PlanRequest, db: AsyncSession = Depends(get_db)):
    task_dicts = [
        {
            "title": t.title,
            "status": t.status,
            "priority": t.priority,
            "due_date": t.due_date.isoformat() if t.due_date else None,
        }
        for t in body.tasks
    ]

    schedule_dicts = await _get_schedule_dicts(db)
    assignment_dicts = await _get_assignment_dicts(db)

    # Merge pending assignments as task entries so AI schedules them
    assignment_task_dicts = [
        {
            "title": f"[作业] {a['course_name']} — {a['title']}",
            "status": "todo",
            "priority": "high",
            "due_date": a["due_date"],
        }
        for a in assignment_dicts
    ]
    all_task_dicts = task_dicts + assignment_task_dicts

    messages = build_plan_generation_messages(
        all_task_dicts,
        body.preferences,
        schedule=schedule_dicts,
        assignments=assignment_dicts,
    )

    try:
        raw = await deepseek_chat(messages)
        plan = json.loads(raw)
    except json.JSONDecodeError:
        plan = {"raw": raw}
    except DeepSeekError as e:
        raise HTTPException(status_code=e.status_code or 502, detail=e.message)

    return PlanResponse(plan=plan, generated_at=datetime.now(timezone.utc))
