import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.models.assignment import Assignment
from app.models.schedule import CourseSchedule
from app.models.study_task import StudyTask
from app.services.deepseek import DeepSeekError, deepseek_chat
from app.services.email_service import send_daily_plan
from app.services.prompts import build_plan_generation_messages

router = APIRouter(tags=["demo"])


class SendPlanEmailRequest(BaseModel):
    email: str
    name: str = "同学"


@router.post("/send-plan-email")
async def send_plan_email(
    body: SendPlanEmailRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Demo: generate a study plan and email it to the specified address."""

    # Fetch pending assignments
    asgn_result = await db.execute(
        select(Assignment)
        .where(Assignment.status != "completed")
        .order_by(Assignment.due_date.nulls_last())
    )
    assignments = asgn_result.scalars().all()

    assignment_dicts = [
        {
            "course_name": a.course_name,
            "title": a.title,
            "description": a.description,
            "due_date": a.due_date.isoformat() if a.due_date else None,
        }
        for a in assignments
    ]

    # Build task list from assignments + study tasks
    task_result = await db.execute(select(StudyTask))
    tasks = task_result.scalars().all()
    task_dicts = [
        {
            "title": t.title,
            "status": t.status,
            "priority": t.priority,
            "due_date": t.due_date.isoformat() if t.due_date else None,
        }
        for t in tasks
    ]
    assignment_task_dicts = [
        {
            "title": f"[作业] {a['course_name']} — {a['title']}",
            "status": "todo",
            "priority": "high",
            "due_date": a["due_date"],
        }
        for a in assignment_dicts
    ]
    all_tasks = task_dicts + assignment_task_dicts

    # Fetch course schedules
    sched_result = await db.execute(
        select(CourseSchedule).order_by(CourseSchedule.day_of_week, CourseSchedule.start_time)
    )
    schedule_dicts = [
        {
            "course_name": s.course_name,
            "day_of_week": s.day_of_week,
            "start_time": str(s.start_time),
            "end_time": str(s.end_time),
            "weeks": s.weeks,
            "classroom": s.classroom,
        }
        for s in sched_result.scalars().all()
    ]

    if not all_tasks:
        raise HTTPException(status_code=400, detail="当前没有待完成的任务或作业，无法生成演示计划")

    messages = build_plan_generation_messages(
        all_tasks,
        preferences=f"为{body.name}生成学习计划",
        schedule=schedule_dicts,
        assignments=assignment_dicts,
    )

    try:
        raw = await deepseek_chat(messages)
        plan = json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError:
        raise HTTPException(status_code=502, detail="AI 返回的内容无法解析为计划")
    except DeepSeekError as e:
        raise HTTPException(status_code=e.status_code or 502, detail=e.message)

    # Send email with full plan data
    success = send_daily_plan(plan, assignments=assignment_dicts, recipient_name=body.name, to=body.email)

    if not success:
        raise HTTPException(status_code=502, detail="邮件发送失败，请检查 SMTP 配置")

    plan_name = plan.get("plan_name", "学习计划") if isinstance(plan, dict) else "学习计划"
    return {
        "message": f"计划已发送至 {body.email}",
        "plan_name": plan_name,
    }
