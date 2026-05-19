from fastapi import APIRouter

from app.api.v1.endpoints import (
    agent,
    assignment,
    demo,
    items,
    plan,
    schedule,
    schedule_config,
    scheduler,
    study_tasks,
)

router = APIRouter(prefix="/v1")
router.include_router(items.router, prefix="/items", tags=["items"])
router.include_router(study_tasks.router, prefix="/tasks", tags=["tasks"])
router.include_router(plan.router, tags=["plan"])
router.include_router(scheduler.router, tags=["scheduler"])
router.include_router(schedule.router, prefix="/schedule", tags=["schedule"])
router.include_router(assignment.router, prefix="/assignments", tags=["assignments"])
router.include_router(demo.router, prefix="/demo", tags=["demo"])
router.include_router(agent.router, prefix="/agent", tags=["agent"])
router.include_router(schedule_config.router, tags=["schedule-config"])
