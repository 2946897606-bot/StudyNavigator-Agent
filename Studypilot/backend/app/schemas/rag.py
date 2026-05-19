import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class RAGQueryRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)


class SourceChunk(BaseModel):
    content: str
    page: int | None = None
    metadata: dict = Field(default_factory=dict)


class RAGQueryResponse(BaseModel):
    answer: str
    sources: list[SourceChunk]
    question: str
    course_id: uuid.UUID


class DocumentResponse(BaseModel):
    id: uuid.UUID
    course_id: uuid.UUID
    filename: str
    chunk_count: int
    uploaded_at: datetime

    model_config = {"from_attributes": True}
