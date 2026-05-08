import uuid
import base64
import logging
import aiofiles
from pathlib import Path
from datetime import datetime, timezone

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.models import ChatAttachment

logger = logging.getLogger(__name__)

# Allowed MIME types mapped to attachment_type
ALLOWED_MIME_TYPES: dict[str, str] = {
    # Images
    "image/png": "image",
    "image/jpeg": "image",
    "image/gif": "image",
    "image/webp": "image",
    # Video
    "video/mp4": "video",
    "video/webm": "video",
    # PDF
    "application/pdf": "pdf",
    # Spreadsheets
    "text/csv": "spreadsheet",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "spreadsheet",
    "application/vnd.ms-excel": "spreadsheet",
    # Text/Code
    "text/plain": "text",
    "text/markdown": "text",
    "text/html": "text",
    "application/json": "code",
    "text/javascript": "code",
    "text/x-python": "code",
    "application/x-python-code": "code",
}

# Models known to support vision/multimodal image input
VISION_CAPABLE_MODELS = {"gpt-4o", "gemini/gemini-2.5-flash", "gemini/gemini-2.0-flash"}

MAX_FILE_SIZE = settings.MAX_UPLOAD_MB * 1024 * 1024


def _get_upload_dir() -> Path:
    upload_dir = Path(settings.UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)
    return upload_dir


def validate_file(file: UploadFile) -> str:
    """Validate MIME type and return the attachment_type. Raises ValueError on invalid."""
    content_type = file.content_type or ""
    if content_type not in ALLOWED_MIME_TYPES:
        raise ValueError(f"Unsupported file type: {content_type}")
    return ALLOWED_MIME_TYPES[content_type]


async def save_file_to_disk(file: UploadFile, user_id: uuid.UUID) -> tuple[str, str, int]:
    """Save uploaded file to disk. Returns (stored_filename, storage_path, file_size)."""
    upload_dir = _get_upload_dir() / str(user_id)
    upload_dir.mkdir(parents=True, exist_ok=True)

    ext = Path(file.filename or "file").suffix
    stored_filename = f"{uuid.uuid4().hex}{ext}"
    storage_path = upload_dir / stored_filename

    file_size = 0
    async with aiofiles.open(storage_path, "wb") as f:
        while chunk := await file.read(1024 * 64):
            file_size += len(chunk)
            if file_size > MAX_FILE_SIZE:
                storage_path.unlink(missing_ok=True)
                raise ValueError(f"File exceeds maximum size of {settings.MAX_UPLOAD_MB}MB")
            await f.write(chunk)

    return stored_filename, str(storage_path), file_size


async def create_attachment(
    db: AsyncSession,
    user_id: uuid.UUID,
    thread_id: uuid.UUID,
    original_filename: str,
    stored_filename: str,
    storage_path: str,
    mime_type: str,
    file_size: int,
    attachment_type: str,
) -> ChatAttachment:
    """Create a DB record for the uploaded attachment (message_id=None at upload time)."""
    attachment = ChatAttachment(
        id=uuid.uuid4(),
        user_id=user_id,
        thread_id=thread_id,
        message_id=None,
        original_filename=original_filename,
        stored_filename=stored_filename,
        storage_path=storage_path,
        public_url=None,
        mime_type=mime_type,
        file_size=file_size,
        attachment_type=attachment_type,
        indexed_status="not_indexed",
        chunk_count=0,
    )
    db.add(attachment)
    await db.flush()
    await db.refresh(attachment)
    return attachment


async def link_attachments_to_message(
    db: AsyncSession,
    attachment_ids: list[uuid.UUID],
    message_id: uuid.UUID,
    user_id: uuid.UUID,
    thread_id: uuid.UUID | None = None,
) -> None:
    """Link previously uploaded attachments to a saved message.

    Validates:
    - Each attachment belongs to the current user
    - Each attachment's thread_id matches (if thread_id provided)
    - Each attachment's message_id is NULL (not yet linked)
    """
    result = await db.execute(
        select(ChatAttachment).where(
            ChatAttachment.id.in_(attachment_ids),
            ChatAttachment.user_id == user_id,
        )
    )
    attachments = list(result.scalars().all())

    if len(attachments) != len(attachment_ids):
        raise ValueError("One or more attachment_ids not found or access denied")

    for att in attachments:
        if thread_id and att.thread_id != thread_id:
            raise ValueError(f"Attachment {att.id} does not belong to thread {thread_id}")
        if att.message_id is not None and att.message_id != message_id:
            raise ValueError(f"Attachment {att.id} is already linked to another message")
        att.message_id = message_id
    await db.flush()


async def get_attachments_by_ids(
    db: AsyncSession, attachment_ids: list[uuid.UUID], user_id: uuid.UUID
) -> list[ChatAttachment]:
    """Fetch attachments by IDs, scoped to user."""
    result = await db.execute(
        select(ChatAttachment).where(
            ChatAttachment.id.in_(attachment_ids),
            ChatAttachment.user_id == user_id,
        )
    )
    return list(result.scalars().all())


async def get_message_attachments(
    db: AsyncSession, message_id: uuid.UUID
) -> list[ChatAttachment]:
    """Fetch all attachments linked to a message."""
    result = await db.execute(
        select(ChatAttachment).where(ChatAttachment.message_id == message_id)
    )
    return list(result.scalars().all())


async def get_thread_message_attachments_map(
    db: AsyncSession, message_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[ChatAttachment]]:
    """Fetch attachments for multiple messages in a single query.
    Returns a dict mapping message_id -> list of attachments."""
    if not message_ids:
        return {}
    result = await db.execute(
        select(ChatAttachment).where(
            ChatAttachment.message_id.in_(message_ids)
        )
    )
    attachments = result.scalars().all()
    att_map: dict[uuid.UUID, list[ChatAttachment]] = {}
    for att in attachments:
        att_map.setdefault(att.message_id, []).append(att)
    return att_map


def is_vision_capable() -> bool:
    """Check if the configured LLM model supports vision/image input."""
    return settings.LLM_MODEL in VISION_CAPABLE_MODELS


def read_image_as_base64(path: Path) -> str:
    """Read an image file and return base64-encoded string."""
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def _extract_video_metadata(path: Path) -> dict:
    """Extract video metadata using OpenCV. Returns dict with duration, resolution, fps."""
    try:
        import cv2
    except ImportError:
        return {"error": "opencv-python not installed"}

    try:
        cap = cv2.VideoCapture(str(path))
        if not cap.isOpened():
            return {"error": "Failed to open video file"}

        fps = cap.get(cv2.CAP_PROP_FPS) or 0
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        duration = frame_count / fps if fps > 0 else 0
        file_size_mb = path.stat().st_size / (1024 * 1024)
        cap.release()

        return {
            "duration_seconds": round(duration, 2),
            "resolution": f"{width}x{height}",
            "fps": round(fps, 2),
            "total_frames": frame_count,
            "file_size_mb": round(file_size_mb, 2),
        }
    except Exception as e:
        return {"error": f"Failed to extract metadata: {e}"}


def _extract_video_frames(path: Path, max_frames: int = 5) -> list[Path]:
    """Extract sample frames from video using OpenCV.

    Extracts first, last, and evenly spaced frames in between.
    Returns list of saved frame image paths.
    """
    try:
        import cv2
    except ImportError:
        logger.warning("opencv-python not installed, skipping frame extraction")
        return []

    try:
        cap = cv2.VideoCapture(str(path))
        if not cap.isOpened():
            return []

        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if frame_count <= 0:
            cap.release()
            return []

        # Calculate frame indices to extract
        if frame_count <= max_frames:
            indices = list(range(frame_count))
        else:
            indices = [
                int(i * (frame_count - 1) / (max_frames - 1))
                for i in range(max_frames)
            ]

        frames_dir = path.parent / f"{path.stem}_frames"
        frames_dir.mkdir(parents=True, exist_ok=True)

        saved: list[Path] = []
        for idx in indices:
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ret, frame = cap.read()
            if not ret:
                continue
            frame_path = frames_dir / f"frame_{idx}.jpg"
            cv2.imwrite(str(frame_path), frame)
            saved.append(frame_path)

        cap.release()
        logger.info(
            "Extracted %d frames from %s at indices %s",
            len(saved), path.name, indices,
        )
        return saved
    except Exception as e:
        logger.warning("Frame extraction failed for %s: %s", path.name, e)
        return []


def _build_video_text_context(filename: str, metadata: dict) -> str:
    """Build a structured text context string from video metadata."""
    if "error" in metadata:
        return (
            f"Video filename: {filename}\n"
            f"Note: Could not extract full metadata ({metadata['error']}).\n"
            f"I can only provide limited analysis based on available information."
        )

    duration = metadata.get("duration_seconds", 0)
    mins, secs = divmod(duration, 60)
    duration_str = f"{int(mins)}m {secs:.1f}s" if mins else f"{secs:.1f}s"

    return (
        f"Video filename: {filename}\n"
        f"Duration: {duration_str}\n"
        f"Resolution: {metadata.get('resolution', 'unknown')}\n"
        f"FPS: {metadata.get('fps', 'unknown')}\n"
        f"Total frames: {metadata.get('total_frames', 'unknown')}\n"
        f"File size: {metadata.get('file_size_mb', 'unknown')} MB\n"
        f"Note: Analysis is based on extracted frames and metadata, not full video playback."
    )


async def extract_text_content(attachment: ChatAttachment) -> str:
    """Extract text content from a non-image attachment for LLM context."""
    path = Path(attachment.storage_path)

    if attachment.attachment_type == "pdf":
        return _extract_pdf(path)
    elif attachment.attachment_type == "spreadsheet":
        return _extract_spreadsheet(path, attachment.mime_type)
    elif attachment.attachment_type in ("text", "code"):
        return await _read_text_file(path)
    elif attachment.attachment_type == "video":
        metadata = _extract_video_metadata(path)
        return _build_video_text_context(attachment.original_filename, metadata)
    return f"[File attached: {attachment.original_filename}]"


def _extract_pdf(path: Path) -> str:
    """Extract text from PDF using pypdf."""
    from pypdf import PdfReader

    try:
        reader = PdfReader(str(path))
        pages = []
        for i, page in enumerate(reader.pages[:20]):
            text = page.extract_text() or ""
            if text.strip():
                pages.append(f"--- Page {i + 1} ---\n{text.strip()}")
        content = "\n\n".join(pages)
        return content[:8000] if content else "[PDF: no extractable text]"
    except Exception:
        return "[PDF: failed to extract text]"


def _extract_spreadsheet(path: Path, mime_type: str) -> str:
    """Extract summary from CSV/Excel using pandas."""
    import pandas as pd

    try:
        if "csv" in mime_type:
            df = pd.read_csv(str(path), nrows=100)
        else:
            df = pd.read_excel(str(path), nrows=100)

        summary_parts = [
            f"Columns: {', '.join(df.columns.tolist())}",
            f"Rows: {len(df)}",
            f"Preview:\n{df.head(20).to_string(index=False)}",
        ]
        content = "\n".join(summary_parts)
        return content[:8000]
    except Exception:
        return "[Spreadsheet: failed to extract data]"


async def _read_text_file(path: Path) -> str:
    """Read text/code file content."""
    try:
        async with aiofiles.open(path, "r", encoding="utf-8", errors="replace") as f:
            content = await f.read(8000)
        return content
    except Exception:
        return "[Text file: failed to read content]"


async def build_attachment_context(
    db: AsyncSession, attachment_ids: list[uuid.UUID], user_id: uuid.UUID
) -> tuple[str, list[dict]]:
    """Build context from current-turn attachments.

    Returns:
        (text_context, image_parts)
        - text_context: combined text from PDFs/spreadsheets/text/code
        - image_parts: list of dicts with base64 image data for multimodal input
    """
    if not attachment_ids:
        return "", []

    attachments = await get_attachments_by_ids(db, attachment_ids, user_id)
    if not attachments:
        return "", []

    text_parts: list[str] = []
    image_parts: list[dict] = []
    att_types = []

    for att in attachments:
        att_types.append(att.attachment_type)
        if att.attachment_type == "image":
            if not is_vision_capable():
                raise RuntimeError(
                    "llm_error: This model does not support image understanding. "
                    f"Current model: {settings.LLM_MODEL}"
                )
            path = Path(att.storage_path)
            b64 = read_image_as_base64(path)
            image_parts.append({
                "type": "image_url",
                "image_url": {
                    "url": f"data:{att.mime_type};base64,{b64}",
                },
            })
        elif att.attachment_type == "video":
            path = Path(att.storage_path)
            # Always extract metadata as text context
            metadata = _extract_video_metadata(path)
            text_parts.append(
                f"[{att.original_filename}]\n"
                + _build_video_text_context(att.original_filename, metadata)
            )
            # Extract sample frames and add as image_parts if vision capable
            if is_vision_capable():
                frames = _extract_video_frames(path, max_frames=5)
                for i, frame_path in enumerate(frames):
                    b64 = read_image_as_base64(frame_path)
                    image_parts.append({
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{b64}",
                        },
                    })
        else:
            content = await extract_text_content(att)
            text_parts.append(f"[{att.original_filename}]\n{content}")

    logger.info(
        "Attachment context built: attachment_ids=%s, types=%s, "
        "text_parts=%d, image_parts=%d",
        [str(aid) for aid in attachment_ids],
        att_types,
        len(text_parts),
        len(image_parts),
    )

    return "\n\n".join(text_parts), image_parts
