import uuid
import logging
from datetime import datetime, timezone

from openai import OpenAIError
from sqlalchemy import select, delete as sa_delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.chains.chat_chain import chat_chain
from app.ai.llm import llm, client as openai_client
from app.core.config import settings
from app.models.models import ChatThread, ChatMessage

from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

logger = logging.getLogger(__name__)


async def get_chat_response(
    message: str,
    user_email: str,
    history: str = "",
    attachment_context: str = "",
    image_parts: list[dict] | None = None,
) -> str:
    """Send user message to the LLM and return response.

    If image_parts are present, uses the OpenAI SDK client for multimodal input.
    Otherwise uses the LCEL chain for text-only calls.
    """
    try:
        if image_parts:
            # Multimodal call via OpenAI SDK client (through LiteLLM proxy)
            return await _get_multimodal_response(
                message, user_email, history, attachment_context, image_parts
            )
        # Text-only call via LCEL chain
        response = await chat_chain.ainvoke(
            {
                "human_input": message,
                "history": history,
                "attachment_context": attachment_context,
            },
            config={"metadata": {"user_email": user_email}},
        )
        return response
    except OpenAIError as e:
        raise RuntimeError(f"llm_error: {str(e)}")
    except RuntimeError:
        raise
    except Exception as e:
        raise RuntimeError(f"unexpected: {str(e)}")


async def _get_multimodal_response(
    message: str,
    user_email: str,
    history: str,
    attachment_context: str,
    image_parts: list[dict],
) -> str:
    """Call LLM with multimodal content (images + text) via OpenAI SDK client."""
    import asyncio

    system_prompt = (
        "You are a helpful AI assistant for Amzur Technologies.\n\n"
        "Instructions:\n"
        "- First answer using current turn attachments if provided.\n"
        "- Use previous chat history only for conversation continuity.\n"
        "- Do not use previous attachment content unless the user explicitly refers to it.\n"
        "- Be concise and accurate.\n"
        "- For video attachments: you receive extracted metadata and sampled frames, "
        "not full video playback. Base your analysis on the frame images and metadata "
        "provided. State this clearly if the user asks about dynamic motion or audio "
        "content you cannot observe from frames alone."
    )

    # Build user content parts: text context + images + user message
    user_content: list[dict] = []

    if history:
        user_content.append({"type": "text", "text": f"Previous Chat History:\n{history}"})

    if attachment_context:
        user_content.append({"type": "text", "text": f"Current Turn Attachments:\n{attachment_context}"})

    # Add image parts
    user_content.extend(image_parts)

    # Add the actual user message
    user_content.append({"type": "text", "text": f"Current User Message:\n{message}"})

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_content},
    ]

    # Run synchronous SDK call in thread pool
    response = await asyncio.to_thread(
        openai_client.chat.completions.create,
        model=settings.LLM_MODEL,
        messages=messages,
        user=user_email,
        extra_body={
            "metadata": {
                "application": settings.APP_NAME,
                "environment": settings.ENVIRONMENT,
            }
        },
    )

    return response.choices[0].message.content or ""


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


async def get_recent_thread_memory(
    db: AsyncSession, thread_id: uuid.UUID, user_id: uuid.UUID, limit: int = 5
) -> str:
    """Fetch the last `limit` interactions (user+assistant pairs) from the DB.

    Returns a formatted string of conversation history, oldest first.
    Joins through ChatThread to ensure the thread belongs to the requesting user.
    """
    # limit interactions = limit * 2 messages
    msg_limit = limit * 2

    result = await db.execute(
        select(ChatMessage)
        .join(ChatThread, ChatMessage.thread_id == ChatThread.id)
        .where(ChatMessage.thread_id == thread_id, ChatThread.user_id == user_id)
        .order_by(ChatMessage.created_at.desc())
        .limit(msg_limit)
    )
    messages = list(result.scalars().all())

    if not messages:
        return ""

    # Reverse to chronological order (old → new)
    messages.reverse()

    history_lines = []
    for msg in messages:
        prefix = "User" if msg.role == "user" else "Assistant"
        history_lines.append(f"{prefix}: {msg.content}")

    return "\n\n".join(history_lines)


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
    user_id: uuid.UUID,
    user_email: str,
    message: str,
    attachment_ids: list[uuid.UUID] | None = None,
) -> str:
    """Save user message, get LLM response, save assistant message, update thread."""
    from app.services.attachment_service import (
        build_attachment_context,
        link_attachments_to_message,
    )
    from app.services.image_generation_service import (
        detect_image_intent,
        generate_image,
        save_generated_image,
    )

    # Fetch last 5 interactions from DB (scoped to thread + user)
    history = await get_recent_thread_memory(db, thread_id, user_id, limit=5)

    # Save user message first
    user_msg = await save_message(db, thread_id, "user", message)

    # Link attachments to user message if any
    if attachment_ids:
        await link_attachments_to_message(db, attachment_ids, user_msg.id, user_id, thread_id)

    # Check if user wants image generation
    if detect_image_intent(message) and not attachment_ids:
        logger.info(
            "Image generation detected: thread_id=%s, prompt=%s",
            thread_id, message[:80],
        )
        try:
            image_bytes, revised_prompt = await generate_image(message, user_email)

            # Save assistant reply
            reply = (
                f"Here's the generated image based on your prompt:\n\n"
                f"*\"{revised_prompt}\"*"
            )
            assistant_msg = await save_message(db, thread_id, "assistant", reply)

            # Save generated image as attachment linked to assistant message
            await save_generated_image(
                db=db,
                image_bytes=image_bytes,
                prompt=message,
                user_id=user_id,
                thread_id=thread_id,
                message_id=assistant_msg.id,
            )
        except RuntimeError:
            raise
        except Exception as e:
            raise RuntimeError(f"unexpected: {str(e)}")
    else:
        # Normal chat flow
        # Build attachment context ONLY from current-turn attachment_ids
        attachment_context = ""
        image_parts: list[dict] = []
        if attachment_ids:
            attachment_context, image_parts = await build_attachment_context(
                db, attachment_ids, user_id
            )

        logger.info(
            "send_message_and_persist: thread_id=%s, attachment_ids=%s, "
            "has_text_context=%s, has_images=%s",
            thread_id,
            [str(aid) for aid in (attachment_ids or [])],
            bool(attachment_context),
            bool(image_parts),
        )

        # Get LLM response
        reply = await get_chat_response(
            message, user_email, history, attachment_context, image_parts
        )

        # Save assistant response
        await save_message(db, thread_id, "assistant", reply)

    # Update thread timestamp and title if first message
    result = await db.execute(select(ChatThread).where(ChatThread.id == thread_id))
    thread = result.scalar_one()
    thread.updated_at = datetime.now(timezone.utc)
    if thread.title == "New Chat" and not history:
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
