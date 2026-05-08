"""RAG service: file ingestion and document Q&A business logic."""
import uuid
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.chains.rag_chain import rag_chain
from app.ai.rag.pdf_ingestion import (
    ingest_file_to_chroma,
    retrieve_relevant_chunks,
    INDEXABLE_TYPES,
)
from app.models.models import ChatAttachment, ChatThread, ChatMessage
from app.services.chat_service import save_message, get_recent_thread_memory

logger = logging.getLogger(__name__)


async def ingest_file(
    db: AsyncSession,
    attachment_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict:
    """Ingest an attachment into ChromaDB for RAG.

    Supports PDF, CSV/Excel, text, and code files.
    Verifies ownership, extracts text, chunks, embeds, and stores vectors.
    Updates attachment record with indexing status.
    """
    # Fetch attachment and verify ownership
    result = await db.execute(
        select(ChatAttachment).where(
            ChatAttachment.id == attachment_id,
            ChatAttachment.user_id == user_id,
        )
    )
    attachment = result.scalar_one_or_none()
    if not attachment:
        raise ValueError("Attachment not found or access denied")

    if attachment.attachment_type not in INDEXABLE_TYPES:
        raise ValueError(
            f"File type '{attachment.attachment_type}' cannot be indexed. "
            f"Supported: {', '.join(sorted(INDEXABLE_TYPES))}"
        )

    # Check if already indexed
    if attachment.indexed_status == "indexed":
        return {
            "attachment_id": str(attachment_id),
            "status": "already_indexed",
            "chunk_count": attachment.chunk_count,
            "message": f"'{attachment.original_filename}' is already indexed",
        }

    # Update status to indexing
    attachment.indexed_status = "indexing"
    await db.commit()

    try:
        chunk_count = await ingest_file_to_chroma(
            file_path=attachment.storage_path,
            user_id=str(user_id),
            thread_id=str(attachment.thread_id),
            attachment_id=str(attachment_id),
            filename=attachment.original_filename,
            attachment_type=attachment.attachment_type,
            mime_type=attachment.mime_type,
        )

        # Update attachment with success
        attachment.indexed_status = "indexed"
        attachment.indexed_at = datetime.now(timezone.utc)
        attachment.chunk_count = chunk_count
        attachment.indexing_error = None
        attachment.chroma_collection = f"user_{user_id}"
        await db.commit()

        return {
            "attachment_id": str(attachment_id),
            "status": "indexed",
            "chunk_count": chunk_count,
            "message": f"Successfully indexed {chunk_count} chunks from '{attachment.original_filename}'",
        }
    except Exception as e:
        logger.error("File ingestion failed: %s", str(e))
        attachment.indexed_status = "failed"
        attachment.indexing_error = str(e)
        await db.commit()
        raise RuntimeError(f"File ingestion failed: {str(e)}")


async def rag_chat(
    db: AsyncSession,
    thread_id: uuid.UUID,
    user_id: uuid.UUID,
    user_email: str,
    question: str,
    attachment_id: uuid.UUID | None = None,
) -> dict:
    """Answer a question about indexed files using RAG.

    If attachment_id is provided, retrieves chunks from that specific file.
    If not, retrieves chunks from all indexed files in the thread.
    """
    # Verify thread ownership
    result = await db.execute(
        select(ChatThread).where(
            ChatThread.id == thread_id,
            ChatThread.user_id == user_id,
        )
    )
    thread = result.scalar_one_or_none()
    if not thread:
        raise ValueError("Thread not found or access denied")

    # If attachment_id provided, verify it's indexed and belongs to user
    if attachment_id:
        result = await db.execute(
            select(ChatAttachment).where(
                ChatAttachment.id == attachment_id,
                ChatAttachment.user_id == user_id,
            )
        )
        attachment = result.scalar_one_or_none()
        if not attachment:
            raise ValueError("Attachment not found or access denied")
        if attachment.indexed_status != "indexed":
            raise ValueError("File is not indexed. Please index it first.")

    # Save user question
    await save_message(db, thread_id, "user", question)

    # Retrieve relevant chunks from ChromaDB
    chunks = await retrieve_relevant_chunks(
        query=question,
        user_id=str(user_id),
        attachment_id=str(attachment_id) if attachment_id else None,
        thread_id=str(thread_id),
        n_results=8,
    )

    if not chunks:
        reply = "I couldn't find any relevant information in the indexed files to answer your question."
        await save_message(db, thread_id, "assistant", reply)
        return {"reply": reply, "sources": []}

    # Build context from chunks
    context_parts = []
    for chunk in chunks:
        label = f"[{chunk['filename']} - Row {chunk['page']}]" if chunk.get("page") else f"[{chunk['filename']}]"
        context_parts.append(f"{label}: {chunk['text']}")
    context = "\n\n---\n\n".join(context_parts)

    # Get conversation history
    history = await get_recent_thread_memory(db, thread_id, user_id, limit=3)

    # Invoke RAG chain
    try:
        reply = await rag_chain.ainvoke(
            {
                "context": context,
                "history": history,
                "question": question,
            },
            config={"metadata": {"user_email": user_email}},
        )
    except Exception as e:
        logger.error("RAG chain error: %s", str(e))
        raise RuntimeError(f"llm_error: {str(e)}")

    # Save assistant response
    await save_message(db, thread_id, "assistant", reply)

    # Build source references
    sources = [
        {"page": c["page"], "score": round(c["score"], 3), "filename": c["filename"]}
        for c in chunks
    ]

    return {"reply": reply, "sources": sources}
