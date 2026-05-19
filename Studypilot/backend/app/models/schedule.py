import uuid
from datetime import time

from sqlalchemy import Integer, String, Time
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class CourseSchedule(Base):
    __tablename__ = "course_schedules"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    course_name: Mapped[str] = mapped_column(String(255), nullable=False)
    day_of_week: Mapped[int] = mapped_column(Integer, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    weeks: Mapped[str] = mapped_column(String(50), default="1-16")
    classroom: Mapped[str | None] = mapped_column(String(100), nullable=True)
    semester: Mapped[str] = mapped_column(String(20), default="2025-2026-1")
