export interface MessageAttachment {
  id: string;
  original_filename: string;
  mime_type: string;
  file_size: number;
  attachment_type: string;
  indexed_status?: string;
}

export interface ChatMessage {
  id?: string;
  role: "user" | "assistant";
  content: string;
  created_at?: string;
  attachments?: MessageAttachment[];
}

export interface ChatThread {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ChatRequest {
  message: string;
  thread_id: string;
  attachment_ids?: string[];
}

export interface ChatResponse {
  reply: string;
}

export interface ChatError {
  error: string;
  message: string;
}

export interface AuthUser {
  user_id: string;
  email: string;
  full_name: string;
}

export interface AuthResponse {
  access_token: string;
  user_id: string;
  email: string;
  full_name: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface SignupRequest {
  email: string;
  full_name: string;
  password: string;
}

export interface ThreadUpdate {
  title: string;
}

export interface UploadedAttachment {
  id: string;
  original_filename: string;
  mime_type: string;
  file_size: number;
  attachment_type: string;
}

export interface AttachmentUploadResponse {
  attachments: UploadedAttachment[];
}

// ── RAG Types ────────────────────────────────────────────────
export interface IngestFileRequest {
  attachment_id: string;
}

export interface IngestFileResponse {
  attachment_id: string;
  status: string;
  chunk_count: number;
  message: string;
}

export interface RagChatRequest {
  thread_id: string;
  attachment_id?: string;
  question: string;
}

export interface RagSource {
  page: number;
  score: number;
  filename: string;
}

export interface RagChatResponse {
  reply: string;
  sources: RagSource[];
}

// ── SQL Q&A Types ────────────────────────────────────────────
export interface SqlAskRequest {
  question: string;
}

export interface SqlAskResponse {
  answer: string;
  sql_query: string;
  rows: Record<string, string | null>[];
  row_count: number;
}
