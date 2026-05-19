from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_db
from app.schemas.scheduler import ScheduleRequest, ScheduleResponse
from app.services.deepseek import DeepSeekError
from app.services.scheduler import analyze_schedule

router = APIRouter(prefix="/scheduler", tags=["scheduler"])


@router.post("/analyze", response_model=ScheduleResponse)
async def analyze(body: ScheduleRequest, db=Depends(get_db)):
    try:
        return await analyze_schedule(
            db=db,
            regenerate_plan=body.regenerate_plan,
            preferences=body.preferences,
        )
    except DeepSeekError as e:
        raise HTTPException(status_code=e.status_code or 502, detail=e.message)
