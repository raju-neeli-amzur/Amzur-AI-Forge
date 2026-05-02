import uuid
from datetime import datetime, timezone

from openai import OpenAIError
from sqlalchemy import select, delete as sa_delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.chains.chat_chain import chat_chain
from app.ai.llm import llm
from app.models.models import ChatThread, ChatMessage

from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser


async def get_chat_response(message: str, user_email: str, history: str = "") -> str:
    """Send user message to the LLM via LangChain LCEL chain and return response."""
    try:
        response = await chat_chain.ainvoke(
            {"human_input": message, "history": history},
            config={"metadata": {"user_email": user_email}},
        )
        return response
    except OpenAIError as e:
        raise RuntimeError(f"llm_error: {str(e)}")
    except Exception as e:
        raise RuntimeError(f"unexpected: {str(e)}")


async def create_thread(db: AsyncSession, user_id: uuid.UUID, title: str = "New Chat") -> ChatThread:
    """Create a new chat thread for the user."""
    thread = ChatThread(id=uuid.uuid4(), user_id=user_id, title=title)
    db.add(thread)
    await db.commit()
    await db.refresh(thread)
    return thread


async def get_user_threads(db: AsyncSession, user_id: uuid.UUID) -> list[ChatThread]:
    """Get all threads for a user, ordered by most recent."""
    result = await db.execute(
        select(ChatThread)
        .where(ChatThread.user_id == user_id)
        .order_by(ChatThread.updated_at.desc())
    )
    return list(result.scalars().all())


async def get_thread_messages(db: AsyncSession, thread_id: uuid.UUID) -> list[ChatMessage]:
    """Get all messages in a thread, ordered chronologically."""
    result = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.thread_id == thread_id)
        .order_by(ChatMessage.created_at.asc())
    )
    return list(result.scalars().all())


async def update_thread(db: AsyncSession, thread_id: uuid.UUID, user_id: uuid.UUID, title: str) -> ChatThread:
    """Rename a thread. Ensures the thread belongs to the user."""
    result = await db.execute(
        select(ChatThread).where(ChatThread.id == thread_id, ChatThread.user_id == user_id)
    )
    thread = result.scalar_one_or_none()
    if not thread:
        raise ValueError("Thread not found")
    thread.title = title
    thread.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(thread)
    return thread


async def delete_thread(db: AsyncSession, thread_id: uuid.UUID, user_id: uuid.UUID) -> None:
    """Delete a thread and its messages. Ensures the thread belongs to the user."""
    result = await db.execute(
        select(ChatThread).where(ChatThread.id == thread_id, ChatThread.user_id == user_id)
    )
    thread = result.scalar_one_or_none()
    if not thread:
        raise ValueError("Thread not found")
    await db.delete(thread)
    await db.commit()


async def save_message(db: AsyncSession, thread_id: uuid.UUID, role: str, content: str) -> ChatMessage:
    """Persist a single message to the database."""
    msg = ChatMessage(id=uuid.uuid4(), thread_id=thread_id, role=role, content=content)
    db.add(msg)
    await db.commit()
    await db.refresh(msg)
    return msg


async def send_message_and_persist(
    db: AsyncSession,
    thread_id: uuid.UUID,
    user_email: str,
    message: str,
) -> str:
    """Save user message, get LLM response, save assistant message, update thread."""
    # Build history from recent messages
    recent = await get_thread_messages(db, thread_id)
    history_lines = []
    for msg in recent[-10:]:  # Last 10 messages for context
        prefix = "User" if msg.role == "user" else "Assistant"
        history_lines.append(f"{prefix}: {msg.content}")
    history = "\n".join(history_lines)

    # Save user message
    await save_message(db, thread_id, "user", message)

    # Get LLM response
    reply = await get_chat_response(message, user_email, history)

    # Save assistant response
    await save_message(db, thread_id, "assistant", reply)

    # Update thread timestamp and title if first message
    result = await db.execute(select(ChatThread).where(ChatThread.id == thread_id))
    thread = result.scalar_one()
    thread.updated_at = datetime.now(timezone.utc)
    if thread.title == "New Chat" and len(recent) == 0:
        thread.title = await generate_thread_title(message, user_email)
    await db.commit()

    return reply


# ── Auto Thread Naming ────────────────────────────────────────

_title_prompt = ChatPromptTemplate.from_messages([
    ("system", "Generate a short title (max 6 words) for a chat conversation that starts with the message below. Return ONLY the title text, no quotes, no punctuation at the end."),
    ("human", "{message}"),
])

_title_chain = _title_prompt | llm | StrOutputParser()


async def generate_thread_title(message: str, user_email: str) -> str:
    """Generate a concise thread title from the first message via LLM. Falls back to truncation."""
    try:
        title = await _title_chain.ainvoke(
            {"message": message},
            config={"metadata": {"user_email": user_email}},
        )
        title = title.strip().strip('"').strip("'")
        return title[:60] if title else message[:40]
    except Exception:
        return message[:40]
