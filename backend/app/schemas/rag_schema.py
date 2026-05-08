"""Pydantic schemas for RAG endpoints."""
from typing import Optional

from pydantic import BaseModel


class IngestFileRequest(BaseModel):
    attachment_id: str


class IngestFileResponse(BaseModel):
    attachment_id: str
    status: str
    chunk_count: int
    message: str


class RagChatRequest(BaseModel):
    thread_id: str
    attachment_id: Optional[str] = None
    question: str


class RagSource(BaseModel):
    page: int
    score: float
    filename: str


class RagChatResponse(BaseModel):
    reply: str
    sources: list[RagSource]
