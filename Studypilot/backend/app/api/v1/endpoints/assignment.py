import base64
import os
import tempfile
from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from openpyxl import load_workbook
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.models.assignment import Assignment
from app.services.vision_service import VisionError, parse_image_to_json

router = APIRouter(tags=["assignments"])

UPLOAD_DIR = os.path.join(tempfile.gettempdir(), "studypilot_uploads")

# ---- request schemas ----

class AssignmentItem(BaseModel):
    course_name: str
    title: str
    description: str | None = None
    due_date: str | None = None

class BatchAssignmentImportRequest(BaseModel):
    assignments: list[AssignmentItem]


class AssignmentUpdate(BaseModel):
    course_name: str | None = None
    title: str | None = None
    description: str | None = None
    due_date: str | None = None


class AssignmentStatusUpdate(BaseModel):
    status: str  # "pending" | "completed" | "archived"


ALLOWED_STATUSES = {"pending", "completed", "archived"}


def _assignment_to_dict(a: Assignment) -> dict:
    return {
        "id": str(a.id),
        "course_name": a.course_name,
        "title": a.title,
        "description": a.description,
        "due_date": a.due_date.isoformat() if a.due_date else None,
        "source": a.source,
        "status": a.status,
    }


def _ensure_upload_dir() -> None:
    os.makedirs(UPLOAD_DIR, exist_ok=True)


def _parse_datetime(raw: Any) -> datetime | None:
    """Normalise a cell value into a timezone-aware datetime, or None."""
    import datetime as dt

    if raw is None:
        return None
    if isinstance(raw, dt.datetime):
        return raw
    s = str(raw).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M"):
        try:
            return dt.datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


@router.post("/import")
async def import_assignments(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Upload an Excel .xlsx file and bulk-insert assignments."""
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
        rows = list(ws.iter_rows(min_row=2, values_only=True))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Excel 解析失败: {e}")

    created = 0
    for row in rows:
        if not row or not row[0]:
            continue
        # Column order: 课程名, 作业标题, 描述, 截止时间
        course_name = str(row[0]).strip() if row[0] else ""
        title = str(row[1]).strip() if len(row) > 1 and row[1] else ""
        if not course_name or not title:
            continue

        description = str(row[2]).strip() if len(row) > 2 and row[2] else None
        due_date = _parse_datetime(row[3]) if len(row) > 3 else None

        assignment = Assignment(
            course_name=course_name,
            title=title,
            description=description,
            due_date=due_date,
        )
        db.add(assignment)
        created += 1

    await db.commit()
    return {"created": created, "message": f"成功导入 {created} 条作业记录"}


ASSIGNMENT_IMAGE_PROMPT = (
    "请从这张作业列表图片中提取所有作业信息，严格按 JSON 数组返回。"
    "每个元素格式："
    '{"course_name":"课程名","title":"作业标题","due_date":"2025-06-01T23:59:59","description":"描述"}'
    "。due_date 格式 ISO 8601，如无法识别时间可置为 null。"
    "只返回 JSON 数组，不要其他文字。"
)


@router.post("/import-image")
async def import_assignment_image(
    file: UploadFile = File(...),
) -> dict:
    """Upload an image, use Doubao Vision to parse assignments, return preview."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="请上传图片文件")

    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="图片大小不能超过 5MB")

    image_b64 = base64.b64encode(content).decode("utf-8")

    try:
        assignments = await parse_image_to_json(image_b64, ASSIGNMENT_IMAGE_PROMPT)
    except VisionError as e:
        raise HTTPException(status_code=e.status_code or 502, detail=e.message)

    return {"assignments": assignments, "count": len(assignments)}


@router.post("/batch-import")
async def batch_import_assignments(
    body: BatchAssignmentImportRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Batch-insert assignments from a pre-parsed JSON array."""
    created = 0
    for item in body.assignments:
        due_date = None
        if item.due_date:
            due_date = _parse_datetime(item.due_date)

        assignment = Assignment(
            course_name=item.course_name,
            title=item.title,
            description=item.description,
            due_date=due_date,
        )
        db.add(assignment)
        created += 1

    await db.commit()
    return {"created": created, "message": f"成功导入 {created} 条作业记录"}


@router.get("/")
async def list_assignments(
    course_name: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """List active (non-completed, non-archived) assignments."""
    stmt = select(Assignment).where(
        Assignment.status.notin_(["completed", "archived"])
    )
    if course_name:
        stmt = stmt.where(Assignment.course_name == course_name)
    stmt = stmt.order_by(Assignment.due_date.nulls_last(), Assignment.course_name)
    result = await db.execute(stmt)
    assignments = result.scalars().all()

    return {
        "total": len(assignments),
        "assignments": [
            _assignment_to_dict(a)
            for a in assignments
        ],
    }


@router.put("/{assignment_id}")
async def update_assignment(
    assignment_id: UUID,
    body: AssignmentUpdate,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Update a single assignment by ID."""
    result = await db.execute(
        select(Assignment).where(Assignment.id == assignment_id)
    )
    assignment = result.scalars().first()
    if assignment is None:
        raise HTTPException(status_code=404, detail="作业不存在")

    if body.course_name is not None:
        assignment.course_name = body.course_name
    if body.title is not None:
        assignment.title = body.title
    if body.description is not None:
        assignment.description = body.description
    if body.due_date is not None:
        assignment.due_date = _parse_datetime(body.due_date)

    await db.commit()
    await db.refresh(assignment)
    return {"message": "作业已更新", "assignment": _assignment_to_dict(assignment)}


@router.delete("/{assignment_id}")
async def delete_assignment(
    assignment_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Delete a single assignment by ID."""
    result = await db.execute(
        select(Assignment).where(Assignment.id == assignment_id)
    )
    assignment = result.scalars().first()
    if assignment is None:
        raise HTTPException(status_code=404, detail="作业不存在")

    await db.delete(assignment)
    await db.commit()
    return {"message": f"已删除作业：{assignment.title}"}


@router.patch("/{assignment_id}/status")
async def update_assignment_status(
    assignment_id: UUID,
    body: AssignmentStatusUpdate,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Update the status of a single assignment (complete / reopen / archive)."""
    if body.status not in ALLOWED_STATUSES:
        raise HTTPException(
            status_code=422,
            detail=f"无效状态：{body.status}，允许的值：{', '.join(ALLOWED_STATUSES)}",
        )

    result = await db.execute(
        select(Assignment).where(Assignment.id == assignment_id)
    )
    assignment = result.scalars().first()
    if assignment is None:
        raise HTTPException(status_code=404, detail="作业不存在")

    assignment.status = body.status
    await db.commit()
    await db.refresh(assignment)

    status_labels = {"completed": "已完成", "pending": "待完成", "archived": "已归档"}
    return {
        "message": f"作业状态已更新为：{status_labels.get(body.status, body.status)}",
        "assignment": _assignment_to_dict(assignment),
    }
