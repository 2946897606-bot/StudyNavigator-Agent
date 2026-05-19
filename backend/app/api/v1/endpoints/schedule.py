import base64
import json
import os
import tempfile
from datetime import time
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from openpyxl import load_workbook
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.models.schedule import CourseSchedule
from app.services.deepseek import DeepSeekError, deepseek_chat
from app.services.vision_service import VisionError, parse_image_to_json

router = APIRouter(tags=["schedule"])

UPLOAD_DIR = os.path.join(tempfile.gettempdir(), "studypilot_uploads")

# ---- request schemas ----

class ParseRequest(BaseModel):
    text: str

class ScheduleItem(BaseModel):
    course_name: str
    day_of_week: int
    start_time: str
    end_time: str
    weeks: str
    classroom: str | None = None

class BatchImportRequest(BaseModel):
    courses: list[ScheduleItem]


class ScheduleUpdate(BaseModel):
    course_name: str | None = None
    day_of_week: int | None = None
    start_time: str | None = None
    end_time: str | None = None
    weeks: str | None = None
    classroom: str | None = None


class ParseResponse(BaseModel):
    courses: list[ScheduleItem]


# ---- helpers ----

def _ensure_upload_dir() -> None:
    os.makedirs(UPLOAD_DIR, exist_ok=True)


def _parse_time(raw: Any) -> time:
    """Normalise a cell value into a datetime.time object."""
    import datetime as dt

    if raw is None:
        return time(0, 0)
    if isinstance(raw, dt.time):
        return raw
    s = str(raw).strip()
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            return dt.datetime.strptime(s, fmt).time()
        except ValueError:
            continue
    return time(0, 0)


def _parse_day(raw: Any) -> int:
    """Normalise a day value to int 1-7."""
    if raw is None:
        return 1
    if isinstance(raw, int):
        return max(1, min(7, raw))
    s = str(raw).strip()
    day_map = {
        "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "日": 7,
        "1": 1, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7,
    }
    for key, val in day_map.items():
        if key in s:
            return val
    try:
        return max(1, min(7, int(s)))
    except ValueError:
        return 1


# ---- endpoints ----

@router.post("/import")
async def import_excel(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Upload an Excel .xlsx file and bulk-insert course schedules."""
    _ensure_upload_dir()

    if not file.filename or not file.filename.lower().endswith((".xlsx", ".xls")):
        raise HTTPException(status_code=400, detail="请上传 .xlsx 或 .xls 格式的文件")

    file_path = os.path.join(UPLOAD_DIR, file.filename)
    content = await file.read()
    with open(file_path, "wb") as f:
        f.write(content)

    try:
        wb = load_workbook(file_path, data_only=True)
        ws = wb.active
        rows = list(ws.iter_rows(min_row=2, values_only=True))  # skip header
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Excel 解析失败: {e}")

    created = 0
    for row in rows:
        if not row or not row[0]:
            continue  # skip empty rows
        # Expected column order: 课程名, 星期几, 开始时间, 结束时间, 周次, 教室
        course_name = str(row[0]).strip() if row[0] else ""
        if not course_name:
            continue

        day_of_week = _parse_day(row[1] if len(row) > 1 else None)
        start_time = _parse_time(row[2] if len(row) > 2 else None)
        end_time = _parse_time(row[3] if len(row) > 3 else None)
        weeks = str(row[4]).strip() if len(row) > 4 and row[4] is not None else "1-16"
        classroom = str(row[5]).strip() if len(row) > 5 and row[5] is not None else None

        schedule = CourseSchedule(
            course_name=course_name,
            day_of_week=day_of_week,
            start_time=start_time,
            end_time=end_time,
            weeks=weeks,
            classroom=classroom,
        )
        db.add(schedule)
        created += 1

    await db.commit()
    return {"created": created, "message": f"成功导入 {created} 条课程记录"}


@router.post("/parse")
async def parse_text(body: ParseRequest) -> dict:
    """Use AI to parse natural-language course descriptions into JSON."""
    messages = [
        {
            "role": "system",
            "content": (
                "你是一个课表解析助手。用户会用自然语言描述课程安排，"
                "你需要将其解析为 JSON 数组。每个元素包含以下字段：\n"
                "- course_name: 课程名称\n"
                "- day_of_week: 星期几 (整数, 1=周一, 7=周日)\n"
                "- start_time: 开始时间, 格式 HH:MM:SS\n"
                "- end_time: 结束时间, 格式 HH:MM:SS\n"
                "- weeks: 周次范围, 如 \"1-16\"\n"
                "- classroom: 教室位置, 未知则为 null\n\n"
                "只返回 JSON 数组，不要其他文字。"
            ),
        },
        {"role": "user", "content": body.text},
    ]

    try:
        raw = await deepseek_chat(messages, temperature=0.3)
        courses = json.loads(raw)
        if not isinstance(courses, list):
            courses = []
    except json.JSONDecodeError:
        raise HTTPException(status_code=502, detail="AI 返回格式异常，请重试")
    except DeepSeekError as e:
        raise HTTPException(status_code=e.status_code or 502, detail=e.message)

    return {"courses": courses}


SCHEDULE_IMAGE_PROMPT = (
    "请从这张课表图片中提取所有课程信息，严格按 JSON 数组返回。"
    "每个元素格式："
    '{"course_name":"课程名","day_of_week":1,"start_time":"08:00","end_time":"09:40","weeks":"1-16","classroom":"教室"}'
    "。day_of_week 1-7 表示周一到周日，时间用 HH:MM，weeks 如不确定可填 1-16。"
    "\n\n若图片只标注了节次而无具体时间，按以下规则映射：\n"
    "1-2节 → 08:00-09:40\n"
    "3-4节 → 10:00-11:40\n"
    "5-6节 → 14:00-15:40\n"
    "7-8节 → 16:00-17:40\n"
    "9-10节 → 19:00-20:40\n"
    "若完全无法判断时间，则填写 start_time: \"19:00\", end_time: \"21:00\"，"
    "并在 classroom 字段的值末尾追加 \" (时间待确认)\"。"
    "只返回 JSON 数组，不要其他文字。"
)


@router.post("/import-image")
async def import_schedule_image(
    file: UploadFile = File(...),
) -> dict:
    """Upload an image, use Doubao Vision to parse the schedule, return preview."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="请上传图片文件")

    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="图片大小不能超过 5MB")

    image_b64 = base64.b64encode(content).decode("utf-8")

    try:
        courses = await parse_image_to_json(image_b64, SCHEDULE_IMAGE_PROMPT)
    except VisionError as e:
        raise HTTPException(status_code=e.status_code or 502, detail=e.message)

    return {"courses": courses, "count": len(courses)}


@router.post("/batch-import")
async def batch_import_schedules(
    body: BatchImportRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Batch-insert schedule courses from a pre-parsed JSON array."""
    created = 0
    for item in body.courses:
        schedule = CourseSchedule(
            course_name=item.course_name,
            day_of_week=item.day_of_week,
            start_time=_parse_time(item.start_time),
            end_time=_parse_time(item.end_time),
            weeks=item.weeks,
            classroom=item.classroom,
        )
        db.add(schedule)
        created += 1

    await db.commit()
    return {"created": created, "message": f"成功导入 {created} 条课程记录"}


@router.get("/")
async def list_schedules(
    semester: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """List all course schedules, optionally filtered by semester."""
    stmt = select(CourseSchedule)
    if semester:
        stmt = stmt.where(CourseSchedule.semester == semester)
    stmt = stmt.order_by(CourseSchedule.day_of_week, CourseSchedule.start_time)
    result = await db.execute(stmt)
    schedules = result.scalars().all()

    return {
        "total": len(schedules),
        "schedules": [
            {
                "id": str(s.id),
                "course_name": s.course_name,
                "day_of_week": s.day_of_week,
                "start_time": str(s.start_time),
                "end_time": str(s.end_time),
                "weeks": s.weeks,
                "classroom": s.classroom,
                "semester": s.semester,
            }
            for s in schedules
        ],
    }


def _schedule_to_dict(s: CourseSchedule) -> dict:
    return {
        "id": str(s.id),
        "course_name": s.course_name,
        "day_of_week": s.day_of_week,
        "start_time": str(s.start_time),
        "end_time": str(s.end_time),
        "weeks": s.weeks,
        "classroom": s.classroom,
        "semester": s.semester,
    }


@router.put("/{schedule_id}")
async def update_schedule(
    schedule_id: UUID,
    body: ScheduleUpdate,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Update a single course schedule by ID."""
    result = await db.execute(
        select(CourseSchedule).where(CourseSchedule.id == schedule_id)
    )
    schedule = result.scalars().first()
    if schedule is None:
        raise HTTPException(status_code=404, detail="课程不存在")

    if body.course_name is not None:
        schedule.course_name = body.course_name
    if body.day_of_week is not None:
        schedule.day_of_week = max(1, min(7, body.day_of_week))
    if body.start_time is not None:
        schedule.start_time = _parse_time(body.start_time)
    if body.end_time is not None:
        schedule.end_time = _parse_time(body.end_time)
    if body.weeks is not None:
        schedule.weeks = body.weeks
    if body.classroom is not None:
        schedule.classroom = body.classroom

    await db.commit()
    await db.refresh(schedule)
    return {"message": "课程已更新", "schedule": _schedule_to_dict(schedule)}


@router.delete("/{schedule_id}")
async def delete_schedule(
    schedule_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Delete a single course schedule by ID."""
    result = await db.execute(
        select(CourseSchedule).where(CourseSchedule.id == schedule_id)
    )
    schedule = result.scalars().first()
    if schedule is None:
        raise HTTPException(status_code=404, detail="课程不存在")

    await db.delete(schedule)
    await db.commit()
    return {"message": f"已删除课程：{schedule.course_name}"}
