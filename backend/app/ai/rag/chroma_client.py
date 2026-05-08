"""ChromaDB client for RAG vector storage."""
import chromadb
from app.core.config import settings


def get_chroma_client() -> chromadb.ClientAPI:
    """Get a persistent ChromaDB client."""
    return chromadb.PersistentClient(path=settings.CHROMA_PERSIST_DIR)


def get_user_collection(user_id: str) -> chromadb.Collection:
    """Get or create a per-user ChromaDB collection."""
    client = get_chroma_client()
    return client.get_or_create_collection(
        name=f"user_{user_id}",
        metadata={"hnsw:space": "cosine"},
    )
