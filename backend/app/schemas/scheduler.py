import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class TaskRisk(BaseModel):
    task_id: uuid.UUID
    title: str
    status: str
    priority: str
    due_date: datetime | None
    hours_remaining: float | None
    risk_level: str  # "critical" / "high" / "medium" / "low"
    risk_score: float  # 0-100
    recommended_action: str  # "IMMEDIATE" / "FOCUS" / "PLAN" / "MAINTAIN"


class ReorderedTask(BaseModel):
    task_id: uuid.UUID
    title: str
    original_priority: str
    recommended_priority: str
    urgency_score: float
    rank: int


class ScheduleRequest(BaseModel):
    regenerate_plan: bool = False
    preferences: str | None = None


class ScheduleResponse(BaseModel):
    analysis_time: datetime
    total_tasks: int
    risk_summary: dict[str, int]  # {"critical": 1, "high": 2, "medium": 0, "low": 5}
    overall_health: str  # "CRITICAL" / "AT_RISK" / "HEALTHY"
    tasks: list[TaskRisk]
    reordered_tasks: list[ReorderedTask]
    generated_plan: dict | None = None
