import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class TaskInput(BaseModel):
    id: str
    title: str
    status: str
    priority: str
    due_date: datetime | None = None


class PlanRequest(BaseModel):
    tasks: list[TaskInput]
    preferences: str | None = None


class PlanResponse(BaseModel):
    plan: dict
    generated_at: datetime
