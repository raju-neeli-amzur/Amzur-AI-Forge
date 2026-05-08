from pydantic import BaseModel
from datetime import datetime
from typing import Optional


class AttachmentOut(BaseModel):
    id: str
    original_filename: str
    mime_type: str
    file_size: int
    attachment_type: str
    public_url: Optional[str] = None
    indexed_status: str = "not_indexed"
    created_at: datetime


class AttachmentUploadResponse(BaseModel):
    attachments: list[AttachmentOut]
