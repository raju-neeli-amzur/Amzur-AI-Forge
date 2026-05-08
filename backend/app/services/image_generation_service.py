import uuid
import base64
import logging
from pathlib import Path

from openai import OpenAIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm import client as openai_client
from app.core.config import settings
from app.models.models import ChatAttachment

logger = logging.getLogger(__name__)

# ── Image Intent Detection ────────────────────────────────────

# Verbs that indicate image creation when combined with a visual noun
_GEN_VERBS = {
    "generate", "create", "make", "design", "produce", "render",
}

# Nouns that indicate the user wants a visual output
_VISUAL_NOUNS = {
    "image", "images", "picture", "pictures", "photo", "photos",
    "photograph", "illustration", "artwork", "art", "graphic",
    "graphics", "poster", "banner", "wallpaper", "icon", "logo",
    "portrait", "drawing", "painting",
}

# Verbs that standalone imply visual creation (no noun required)
_ART_VERBS = {"draw", "paint", "sketch", "visualize", "illustrate"}


def detect_image_intent(message: str) -> bool:
    """Check if the user message is requesting image generation.

    Uses a word-set approach:
    - Standalone art verbs (draw, paint, sketch) always signal intent.
    - Generation verbs (generate, create, make) + visual nouns (image, picture, photo)
      signal intent even when separated by other words.
    """
    words = set(message.lower().split())

    # Standalone art verbs always indicate image generation
    if words & _ART_VERBS:
        return True

    # Generation verb + visual noun combination
    return bool((words & _GEN_VERBS) and (words & _VISUAL_NOUNS))


async def generate_image(
    prompt: str,
    user_email: str,
) -> tuple[bytes, str]:
    """Call the LiteLLM image generation model.

    Returns:
        (image_bytes, revised_prompt) - the generated image data and the prompt used
    """
    import asyncio

    logger.info(
        "Generating image: prompt=%s, user=%s, model=%s",
        prompt[:80],
        user_email,
        settings.IMAGE_GEN_MODEL,
    )

    try:
        response = await asyncio.to_thread(
            openai_client.images.generate,
            model=settings.IMAGE_GEN_MODEL,
            prompt=prompt,
            n=1,
            response_format="b64_json",
            user=user_email,
        )
    except OpenAIError as e:
        logger.error("Image generation failed: %s", e)
        raise RuntimeError(f"llm_error: Image generation failed - {str(e)}")
    except Exception as e:
        logger.error("Unexpected image generation error: %s", e)
        raise RuntimeError(f"unexpected: Image generation error - {str(e)}")

    image_data = response.data[0]
    b64_str = image_data.b64_json
    if not b64_str:
        raise RuntimeError("llm_error: Image generation returned no data")

    image_bytes = base64.b64decode(b64_str)
    revised_prompt = image_data.revised_prompt or prompt

    logger.info("Image generated successfully: %d bytes", len(image_bytes))
    return image_bytes, revised_prompt


async def save_generated_image(
    db: AsyncSession,
    image_bytes: bytes,
    prompt: str,
    user_id: uuid.UUID,
    thread_id: uuid.UUID,
    message_id: uuid.UUID,
) -> ChatAttachment:
    """Save generated image to disk and create DB record."""
    # Save to uploads directory
    upload_dir = Path(settings.UPLOAD_DIR) / str(user_id) / "generated"
    upload_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{uuid.uuid4().hex}.png"
    file_path = upload_dir / filename

    file_path.write_bytes(image_bytes)

    # Create attachment record
    attachment = ChatAttachment(
        id=uuid.uuid4(),
        user_id=user_id,
        thread_id=thread_id,
        message_id=message_id,
        original_filename=f"generated_{filename}",
        stored_filename=filename,
        storage_path=str(file_path),
        mime_type="image/png",
        file_size=len(image_bytes),
        attachment_type="generated_image",
    )
    db.add(attachment)
    await db.commit()
    await db.refresh(attachment)

    logger.info(
        "Saved generated image: attachment_id=%s, path=%s, prompt=%s",
        attachment.id, file_path, prompt[:60],
    )
    return attachment
