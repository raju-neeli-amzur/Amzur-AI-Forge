import uuid
from pathlib import Path
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Form
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.api.deps import get_current_user
from app.models.models import Profile
from app.schemas.thread_schema import (
    ThreadCreate, ThreadUpdate, ThreadOut, MessageOut, MessageAttachmentOut, ChatRequest,
)
from app.schemas.chat_schema import ChatResponse
from app.schemas.attachment_schema import AttachmentOut, AttachmentUploadResponse
from app.services.chat_service import (
    create_thread,
    get_user_threads,
    get_thread_messages,
    update_thread,
    delete_thread,
    send_message_and_persist,
)
from app.services.attachment_service import (
    validate_file,
    save_file_to_disk,
    create_attachment,
    get_message_attachments,
    get_thread_message_attachments_map,
    get_attachments_by_ids,
)

router = APIRouter(prefix="/api", tags=["chat"])


@router.post("/threads", response_model=ThreadOut)
async def create_new_thread(
    request: ThreadCreate,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    thread = await create_thread(db, current_user.id, request.title)
    return ThreadOut(
        id=str(thread.id),
        title=thread.title,
        created_at=thread.created_at,
        updated_at=thread.updated_at,
    )


@router.get("/threads", response_model=list[ThreadOut])
async def list_threads(
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    threads = await get_user_threads(db, current_user.id)
    return [
        ThreadOut(id=str(t.id), title=t.title, created_at=t.created_at, updated_at=t.updated_at)
        for t in threads
    ]


@router.get("/threads/{thread_id}/messages", response_model=list[MessageOut])
async def list_messages(
    thread_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    messages = await get_thread_messages(db, uuid.UUID(thread_id))
    message_ids = [m.id for m in messages]
    att_map = await get_thread_message_attachments_map(db, message_ids)

    result = []
    for m in messages:
        msg_attachments = att_map.get(m.id, [])
        result.append(
            MessageOut(
                id=str(m.id),
                thread_id=str(m.thread_id),
                role=m.role,
                content=m.content,
                created_at=m.created_at,
                attachments=[
                    MessageAttachmentOut(
                        id=str(a.id),
                        original_filename=a.original_filename,
                        mime_type=a.mime_type,
                        file_size=a.file_size,
                        attachment_type=a.attachment_type,
                        indexed_status=a.indexed_status or "not_indexed",
                    )
                    for a in msg_attachments
                ],
            )
        )
    return result


@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    try:
        attachment_ids = (
            [uuid.UUID(aid) for aid in request.attachment_ids]
            if request.attachment_ids
            else []
        )
        reply = await send_message_and_persist(
            db=db,
            thread_id=uuid.UUID(request.thread_id),
            user_id=current_user.id,
            user_email=current_user.email,
            message=request.message,
            attachment_ids=attachment_ids,
        )
        return ChatResponse(reply=reply)
    except ValueError as e:
        raise HTTPException(
            status_code=400,
            detail={"error": "bad_request", "message": str(e)},
        )
    except RuntimeError as e:
        error_msg = str(e)
        if error_msg.startswith("llm_error:"):
            raise HTTPException(
                status_code=502,
                detail={"error": "llm_error", "message": error_msg[10:].strip()},
            )
        raise HTTPException(
            status_code=500,
            detail={"error": "unexpected", "message": error_msg},
        )


@router.put("/threads/{thread_id}", response_model=ThreadOut)
async def rename_thread(
    thread_id: str,
    request: ThreadUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    try:
        thread = await update_thread(db, uuid.UUID(thread_id), current_user.id, request.title)
    except ValueError as e:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": str(e)})
    return ThreadOut(
        id=str(thread.id),
        title=thread.title,
        created_at=thread.created_at,
        updated_at=thread.updated_at,
    )


@router.delete("/threads/{thread_id}")
async def remove_thread(
    thread_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    try:
        await delete_thread(db, uuid.UUID(thread_id), current_user.id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": str(e)})
    return {"message": "Thread deleted"}


@router.post("/chat/attachments/upload", response_model=AttachmentUploadResponse)
async def upload_attachments(
    thread_id: str = Form(...),
    files: list[UploadFile] = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    """Upload one or more attachments. Returns attachment IDs to include in chat request."""
    results = []
    try:
        for file in files:
            try:
                attachment_type = validate_file(file)
            except ValueError as e:
                raise HTTPException(
                    status_code=400,
                    detail={"error": "invalid_file", "message": str(e)},
                )

            try:
                stored_filename, storage_path, file_size = await save_file_to_disk(
                    file, current_user.id
                )
            except ValueError as e:
                raise HTTPException(
                    status_code=400,
                    detail={"error": "file_too_large", "message": str(e)},
                )

            attachment = await create_attachment(
                db=db,
                user_id=current_user.id,
                thread_id=uuid.UUID(thread_id),
                original_filename=file.filename or "unnamed",
                stored_filename=stored_filename,
                storage_path=storage_path,
                mime_type=file.content_type or "",
                file_size=file_size,
                attachment_type=attachment_type,
            )
            results.append(
                AttachmentOut(
                    id=str(attachment.id),
                    original_filename=attachment.original_filename,
                    mime_type=attachment.mime_type,
                    file_size=attachment.file_size,
                    attachment_type=attachment.attachment_type,
                    public_url=attachment.public_url,
                    indexed_status=attachment.indexed_status,
                    created_at=attachment.created_at,
                )
            )

        # Single commit after all files processed
        await db.commit()
    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=500,
            detail={"error": "upload_failed", "message": str(e)},
        )

    return AttachmentUploadResponse(attachments=results)


@router.get("/attachments/{attachment_id}/file")
async def serve_attachment_file(
    attachment_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    """Serve an uploaded attachment file. Auth-gated to file owner."""
    attachments = await get_attachments_by_ids(
        db, [uuid.UUID(attachment_id)], current_user.id
    )
    if not attachments:
        raise HTTPException(
            status_code=404,
            detail={"error": "not_found", "message": "Attachment not found"},
        )
    att = attachments[0]
    file_path = Path(att.storage_path)
    if not file_path.exists():
        raise HTTPException(
            status_code=404,
            detail={"error": "not_found", "message": "File not found on disk"},
        )
    return FileResponse(
        path=str(file_path),
        media_type=att.mime_type,
        filename=att.original_filename,
    )
