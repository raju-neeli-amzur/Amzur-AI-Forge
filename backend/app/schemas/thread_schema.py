from pydantic import BaseModel
from datetime import datetime
from typing import Optional


class ThreadCreate(BaseModel):
    title: str = "New Chat"


class ThreadUpdate(BaseModel):
    title: str


class ThreadOut(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime


class MessageAttachmentOut(BaseModel):
    id: str
    original_filename: str
    mime_type: str
    file_size: int
    attachment_type: str
    indexed_status: str = "not_indexed"


class MessageOut(BaseModel):
    id: str
    thread_id: str
    role: str
    content: str
    created_at: datetime
    attachments: list[MessageAttachmentOut] = []


class ChatRequest(BaseModel):
    message: str
    thread_id: str
    attachment_ids: Optional[list[str]] = None
