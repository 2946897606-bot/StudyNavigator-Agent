import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud.study_task import get_tasks
from app.models.assignment import Assignment
from app.models.schedule import CourseSchedule
from app.schemas.scheduler import (
    ReorderedTask,
    ScheduleResponse,
    TaskRisk,
)
from app.services.deepseek import deepseek_chat
from app.services.prompts import build_plan_generation_messages


def _hours_remaining(due_date: datetime | None) -> float | None:
    if due_date is None:
        return None
    now = datetime.now(timezone.utc)
    if due_date.tzinfo is None:
        due_date = due_date.replace(tzinfo=timezone.utc)
    return (due_date - now).total_seconds() / 3600


def calculate_risk(task_id: uuid.UUID, title: str, status: str, priority: str, due_date: datetime | None) -> TaskRisk:
    hours = _hours_remaining(due_date)

    if hours is None:
        risk_level = "low"
        risk_score = 20.0
    elif hours < 0:
        risk_level = "critical"
        risk_score = 100.0
    elif hours < 6:
        risk_level = "critical"
        risk_score = 95.0
    elif hours < 24:
        risk_level = "high"
        risk_score = 80.0
    elif hours < 72:
        risk_level = "medium"
        risk_score = 50.0
    else:
        risk_level = "low"
        risk_score = 20.0

    priority_mult = {"high": 1.5, "medium": 1.0, "low": 0.7}
    risk_score = min(risk_score * priority_mult.get(priority, 1.0), 100.0)

    if hours is not None and hours < 0 and status != "completed":
        risk_score = min(risk_score + 10, 100.0)

    if risk_score >= 80:
        action = "IMMEDIATE"
    elif risk_score >= 50:
        action = "FOCUS"
    elif risk_score >= 30:
        action = "PLAN"
    else:
        action = "MAINTAIN"

    return TaskRisk(
        task_id=task_id,
        title=title,
        status=status,
        priority=priority,
        due_date=due_date,
        hours_remaining=round(hours, 1) if hours is not None else None,
        risk_level=risk_level,
        risk_score=round(risk_score, 1),
        recommended_action=action,
    )


def reorder_tasks(risks: list[TaskRisk]) -> list[ReorderedTask]:
    status_mult = {"todo": 1.2, "in_progress": 1.0, "completed": 0.0}

    scored: list[tuple[TaskRisk, float]] = []
    for r in risks:
        urgency = r.risk_score * status_mult.get(r.status, 1.0)
        scored.append((r, urgency))

    scored.sort(key=lambda x: x[1], reverse=True)
    total = len(scored) or 1

    result: list[ReorderedTask] = []
    for rank, (risk, urgency) in enumerate(scored, start=1):
        percentile = rank / total
        if percentile <= 0.20:
            rec_priority = "high"
        elif percentile <= 0.70:
            rec_priority = "medium"
        else:
            rec_priority = "low"

        result.append(
            ReorderedTask(
                task_id=risk.task_id,
                title=risk.title,
                original_priority=risk.priority,
                recommended_priority=rec_priority,
                urgency_score=round(urgency, 1),
                rank=rank,
            )
        )

    return result


def _overall_health(summary: dict[str, int]) -> str:
    if summary.get("critical", 0) > 0:
        return "CRITICAL"
    if summary.get("high", 0) > summary.get("low", 0):
        return "AT_RISK"
    return "HEALTHY"


async def analyze_schedule(
    db: AsyncSession,
    regenerate_plan: bool = False,
    preferences: str | None = None,
) -> ScheduleResponse:
    tasks = await get_tasks(db)

    # Fetch pending assignments and treat them as task risks
    asgn_result = await db.execute(
        select(Assignment).where(
            Assignment.status.notin_(["completed", "archived"])
        ).order_by(Assignment.due_date.nulls_last())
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

    risks = [
        calculate_risk(
            task_id=t.id,
            title=t.title,
            status=t.status,
            priority=t.priority,
            due_date=t.due_date,
        )
        for t in tasks
    ]

    # Add assignment risks with "作业" label
    for a in assignments:
        risks.append(
            calculate_risk(
                task_id=a.id,
                title=f"[作业] {a.course_name} — {a.title}",
                status="todo" if a.status != "completed" else "completed",
                priority="high",
                due_date=a.due_date,
            )
        )

    risk_summary: dict[str, int] = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for r in risks:
        risk_summary[r.risk_level] += 1

    reordered = reorder_tasks(risks)

    generated_plan = None
    if regenerate_plan:
        task_dicts = [
            {
                "title": t.title,
                "status": t.status,
                "priority": t.priority,
                "due_date": t.due_date.isoformat() if t.due_date else None,
            }
            for t in tasks
        ]

        # Merge assignments as task entries for plan generation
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

        # query course schedules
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

        messages = build_plan_generation_messages(
            all_task_dicts, preferences,
            schedule=schedule_dicts,
            assignments=assignment_dicts,
        )
        raw = await deepseek_chat(messages)
        try:
            generated_plan = json.loads(raw)
        except json.JSONDecodeError:
            generated_plan = {"raw": raw}

    return ScheduleResponse(
        analysis_time=datetime.now(timezone.utc),
        total_tasks=len(tasks) + len(assignments),
        risk_summary=risk_summary,
        overall_health=_overall_health(risk_summary),
        tasks=risks,
        reordered_tasks=reordered,
        generated_plan=generated_plan,
    )
