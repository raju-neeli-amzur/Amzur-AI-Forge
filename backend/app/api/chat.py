import uuid
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.api.deps import get_current_user
from app.models.models import Profile
from app.schemas.thread_schema import ThreadCreate, ThreadUpdate, ThreadOut, MessageOut, ChatRequest
from app.schemas.chat_schema import ChatResponse
from app.services.chat_service import (
    create_thread,
    get_user_threads,
    get_thread_messages,
    update_thread,
    delete_thread,
    send_message_and_persist,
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
    return [
        MessageOut(
            id=str(m.id),
            thread_id=str(m.thread_id),
            role=m.role,
            content=m.content,
            created_at=m.created_at,
        )
        for m in messages
    ]


@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    try:
        reply = await send_message_and_persist(
            db=db,
            thread_id=uuid.UUID(request.thread_id),
            user_email=current_user.email,
            message=request.message,
        )
        return ChatResponse(reply=reply)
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
