"""RAG router: file ingestion and document Q&A endpoints."""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.models import Profile
from app.schemas.rag_schema import (
    IngestFileRequest,
    IngestFileResponse,
    RagChatRequest,
    RagChatResponse,
)
from app.services.rag_service import ingest_file, rag_chat

router = APIRouter(prefix="/api/rag", tags=["rag"])


@router.post("/ingest-file", response_model=IngestFileResponse)
async def ingest_file_endpoint(
    body: IngestFileRequest,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    """Ingest a file attachment into the vector store for RAG."""
    try:
        result = await ingest_file(
            db=db,
            attachment_id=uuid.UUID(body.attachment_id),
            user_id=current_user.id,
        )
        return IngestFileResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail={"error": "bad_request", "message": str(e)})
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail={"error": "ingestion_error", "message": str(e)})


@router.post("/chat", response_model=RagChatResponse)
async def rag_chat_endpoint(
    body: RagChatRequest,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    """Ask a question about indexed documents."""
    try:
        result = await rag_chat(
            db=db,
            thread_id=uuid.UUID(body.thread_id),
            user_id=current_user.id,
            user_email=current_user.email,
            question=body.question,
            attachment_id=uuid.UUID(body.attachment_id) if body.attachment_id else None,
        )
        return RagChatResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail={"error": "bad_request", "message": str(e)})
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail={"error": "llm_error", "message": str(e)})
