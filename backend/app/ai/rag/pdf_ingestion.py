"""File ingestion: extract text from PDF/CSV/Excel/text, chunk, embed, store in ChromaDB."""
import uuid
import logging
from pathlib import Path

from pypdf import PdfReader

from app.ai.llm import embeddings
from app.ai.rag.chroma_client import get_user_collection

logger = logging.getLogger(__name__)

# Chunking parameters
CHUNK_SIZE = 1000
CHUNK_OVERLAP = 200

# File types that can be indexed
INDEXABLE_TYPES = {"pdf", "spreadsheet", "text", "code"}


def extract_pdf_text(file_path: str) -> list[dict]:
    """Extract text from PDF, returning list of {page, text} dicts."""
    reader = PdfReader(file_path)
    pages = []
    for i, page in enumerate(reader.pages):
        text = page.extract_text() or ""
        if text.strip():
            pages.append({"page": i + 1, "text": text.strip()})
    return pages


def extract_csv_text(file_path: str, mime_type: str) -> list[dict]:
    """Extract text from CSV/Excel, returning list of {row_number, text, columns} dicts.

    Each row becomes a separate chunk for precise row-level retrieval.
    """
    import pandas as pd

    path = Path(file_path)
    if mime_type == "text/csv" or path.suffix.lower() == ".csv":
        df = pd.read_csv(file_path)
    else:
        df = pd.read_excel(file_path)

    columns = list(df.columns)
    col_header = ", ".join(str(c) for c in columns)
    rows = []

    for idx, row in df.iterrows():
        parts = [f"{col}: {row[col]}" for col in columns]
        row_text = f"Row {idx + 1} | {' | '.join(parts)}"
        rows.append({
            "row_number": int(idx) + 1,
            "text": row_text,
            "columns": col_header,
        })

    return rows


def extract_text_content(file_path: str) -> list[dict]:
    """Extract text from plain text/code files, returning list of {page, text} dicts."""
    path = Path(file_path)
    text = path.read_text(encoding="utf-8", errors="replace")
    if not text.strip():
        return []
    return [{"page": 1, "text": text.strip()}]


def chunk_pages(pages: list[dict]) -> list[dict]:
    """Split pages into smaller chunks with overlap.

    Returns list of {text, page, chunk_index} dicts.
    """
    chunks = []
    chunk_index = 0

    for page_data in pages:
        text = page_data["text"]
        page_num = page_data["page"]
        start = 0

        while start < len(text):
            end = start + CHUNK_SIZE
            chunk_text = text[start:end]

            if chunk_text.strip():
                chunks.append({
                    "text": chunk_text.strip(),
                    "page": page_num,
                    "chunk_index": chunk_index,
                })
                chunk_index += 1

            start += CHUNK_SIZE - CHUNK_OVERLAP

    return chunks


async def ingest_file_to_chroma(
    file_path: str,
    user_id: str,
    thread_id: str,
    attachment_id: str,
    filename: str,
    attachment_type: str,
    mime_type: str,
) -> int:
    """Extract file text, chunk it, embed chunks, and store in ChromaDB.

    Supports PDF, CSV/Excel, and text/code files.
    Returns the number of chunks stored.
    """
    import asyncio

    logger.info(
        "Ingesting file: file=%s, type=%s, user=%s, attachment=%s",
        filename, attachment_type, user_id, attachment_id,
    )

    # Extract text based on file type
    if attachment_type == "pdf":
        pages = extract_pdf_text(file_path)
        if not pages:
            raise ValueError("PDF has no extractable text")
        chunks = chunk_pages(pages)
    elif attachment_type == "spreadsheet":
        rows = extract_csv_text(file_path, mime_type)
        if not rows:
            raise ValueError("Spreadsheet has no data rows")
        # Each row is its own chunk for precise retrieval
        chunks = [
            {
                "text": r["text"],
                "page": r["row_number"],
                "chunk_index": i,
                "columns": r.get("columns", ""),
            }
            for i, r in enumerate(rows)
        ]
    elif attachment_type in ("text", "code"):
        text_parts = extract_text_content(file_path)
        if not text_parts:
            raise ValueError("File has no extractable text")
        chunks = chunk_pages(text_parts)
    else:
        raise ValueError(f"Unsupported file type for indexing: {attachment_type}")

    if not chunks:
        raise ValueError("File produced no usable text chunks")

    logger.info("File chunked: %d chunks from %s", len(chunks), filename)

    # Generate embeddings via LiteLLM proxy
    texts = [c["text"] for c in chunks]
    embedded_vectors = await asyncio.to_thread(
        embeddings.embed_documents, texts
    )

    # Store in ChromaDB
    collection = get_user_collection(user_id)

    ids = [f"{attachment_id}_{c['chunk_index']}" for c in chunks]
    metadatas = [
        {
            "user_id": user_id,
            "thread_id": thread_id,
            "attachment_id": attachment_id,
            "filename": filename,
            "page_number": c["page"],
            "chunk_index": c["chunk_index"],
            "file_type": attachment_type,
        }
        for c in chunks
    ]
    documents = texts

    collection.upsert(
        ids=ids,
        embeddings=embedded_vectors,
        documents=documents,
        metadatas=metadatas,
    )

    logger.info(
        "File ingested into ChromaDB: collection=user_%s, chunks=%d",
        user_id, len(chunks),
    )
    return len(chunks)


async def retrieve_relevant_chunks(
    query: str,
    user_id: str,
    attachment_id: str | None = None,
    thread_id: str | None = None,
    n_results: int = 5,
) -> list[dict]:
    """Retrieve relevant chunks from ChromaDB for a query.

    If attachment_id is provided, filters to that specific file.
    If only thread_id is provided, retrieves from all indexed files in the thread.
    Returns list of {text, page, score, filename} dicts.
    """
    import asyncio

    collection = get_user_collection(user_id)

    # Embed the query
    query_embedding = await asyncio.to_thread(
        embeddings.embed_query, query
    )

    # Build metadata filter
    if attachment_id:
        where_filter = {"attachment_id": attachment_id}
    elif thread_id:
        where_filter = {"thread_id": thread_id}
    else:
        where_filter = {"user_id": user_id}

    # Query ChromaDB with metadata filter
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=n_results,
        where=where_filter,
        include=["documents", "metadatas", "distances"],
    )

    chunks = []
    if results["documents"] and results["documents"][0]:
        for i, doc in enumerate(results["documents"][0]):
            meta = results["metadatas"][0][i] if results["metadatas"] else {}
            distance = results["distances"][0][i] if results["distances"] else 0
            chunks.append({
                "text": doc,
                "page": meta.get("page_number", 0),
                "filename": meta.get("filename", ""),
                "score": 1 - distance,  # Convert distance to similarity
            })

    return chunks
