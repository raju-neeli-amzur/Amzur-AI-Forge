-- Migration: Add RAG indexing columns + public_url to chat_attachments
-- Run this against Supabase PostgreSQL if Alembic is not used

ALTER TABLE chat_attachments
ADD COLUMN IF NOT EXISTS public_url VARCHAR NULL,
ADD COLUMN IF NOT EXISTS indexed_status VARCHAR(50) NOT NULL DEFAULT 'not_indexed',
ADD COLUMN IF NOT EXISTS indexed_at TIMESTAMPTZ NULL,
ADD COLUMN IF NOT EXISTS chunk_count INTEGER NOT NULL DEFAULT 0,
ADD COLUMN IF NOT EXISTS indexing_error TEXT NULL;

CREATE INDEX IF NOT EXISTS ix_chat_attachments_indexed_status
ON chat_attachments(indexed_status);

CREATE INDEX IF NOT EXISTS ix_chat_attachments_message_id
ON chat_attachments(message_id);

CREATE INDEX IF NOT EXISTS ix_chat_attachments_thread_id
ON chat_attachments(thread_id);
