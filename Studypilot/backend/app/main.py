import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime

import httpx
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from app.api.v1.router import router as v1_router
from app.config import settings
from app.database import async_session

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s: %(message)s")
logger = logging.getLogger("studypilot.scheduler")
logger.setLevel(logging.INFO)

scheduler = BackgroundScheduler(timezone="Asia/Shanghai")


# ---- Agent wakeup wrappers ----

async def _wake_agent(trigger: str, target_email: str | None = None) -> dict:
    """Wake the Agent via its HTTP endpoint to let it decide what to do."""
    payload: dict = {"trigger": trigger}
    if target_email:
        payload["target_email"] = target_email

    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(
                "http://127.0.0.1:8000/api/v1/agent/wakeup",
                json=payload,
            )
            resp.raise_for_status()
            return resp.json()
    except httpx.HTTPError as e:
        logger.error("Agent wakeup failed (%s): %s", trigger, e)
        return {"error": str(e)}
    except Exception:
        logger.exception("Agent wakeup unexpected error (%s)", trigger)
        return {"error": "unexpected"}


def daily_wakeup() -> None:
    """Default 7am wakeup — fallback when no DB schedules exist."""
    try:
        result = asyncio.run(_wake_agent("daily_wakeup"))
        logger.info("Agent daily wakeup result: %s", result)
    except Exception:
        logger.exception("daily_wakeup failed")


def deadline_check() -> None:
    """Hourly deadline check."""
    try:
        result = asyncio.run(_wake_agent("deadline_check"))
        logger.info("Agent deadline check result: %s", result)
    except Exception:
        logger.exception("deadline_check failed")


def _make_scheduled_job(email: str):
    """Create a job function that wakes the Agent for a specific target email."""

    def run() -> None:
        try:
            result = asyncio.run(_wake_agent("scheduled_daily_plan", target_email=email))
            logger.info("Scheduled plan sent to %s: %s", email, result)
        except Exception:
            logger.exception("Scheduled plan failed for %s", email)

    return run


async def _load_db_schedules() -> list[dict]:
    """Read enabled schedules from the database."""
    try:
        async with async_session() as db:
            from app.models.schedule_config import AgentSchedule

            result = await db.execute(
                select(AgentSchedule).where(AgentSchedule.enabled == True)
            )
            rows = result.scalars().all()
            return [
                {
                    "id": str(r.id),
                    "type": r.schedule_type,
                    "cron": r.cron_expression,
                    "email": r.target_email,
                }
                for r in rows
            ]
    except Exception:
        logger.exception("Failed to load DB schedules")
        return []


# ---- lifespan ----

@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.ENABLE_SCHEDULER:
        # Always register the default wakeup and deadline check as fallback
        scheduler.add_job(
            daily_wakeup,
            CronTrigger(hour=7, minute=0),
            id="daily_wakeup",
            name="Default daily Agent wakeup (7:00)",
        )
        scheduler.add_job(
            deadline_check,
            CronTrigger(minute=0),
            id="deadline_check",
            name="Hourly Agent deadline check",
        )

        # Load and register DB-backed schedules
        db_schedules = await _load_db_schedules()
        for s in db_schedules:
            job_id = f"db_{s['type']}_{s['id'][:8]}"
            try:
                parts = s["cron"].split()
                if len(parts) == 5:
                    scheduler.add_job(
                        _make_scheduled_job(s["email"]),
                        CronTrigger(
                            minute=parts[0],
                            hour=parts[1],
                            day=parts[2],
                            month=parts[3],
                            day_of_week=parts[4],
                        ),
                        id=job_id,
                        name=f"DB schedule: {s['type']} → {s['email']}",
                    )
                    logger.info("Registered DB schedule %s: %s", job_id, s["cron"])
            except Exception:
                logger.exception("Failed to register DB schedule %s", s)

        scheduler.start()
        logger.info("Scheduler started with %d job(s)", len(scheduler.get_jobs()))
    else:
        logger.info("Scheduler disabled (ENABLE_SCHEDULER=false)")

    yield

    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Scheduler shut down")


# ---- app ----

app = FastAPI(title=settings.APP_NAME, debug=settings.DEBUG, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(v1_router, prefix="/api")


@app.get("/health")
async def health_check():
    return {"status": "ok"}
