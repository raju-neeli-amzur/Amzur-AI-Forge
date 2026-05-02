import type {
  ChatRequest,
  ChatResponse,
  ChatThread,
  ChatMessage,
  AuthResponse,
  AuthUser,
  LoginRequest,
  SignupRequest,
  ThreadUpdate,
} from "../types/chat";

const API_BASE = "http://localhost:8000";

async function apiRequest<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${url}`, {
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    ...options,
  });

  if (!res.ok) {
    const body = await res.json().catch(() => null);
    const message = body?.detail?.message || body?.detail || "Something went wrong";
    throw new Error(message);
  }

  return res.json();
}

// ── Auth ─────────────────────────────────────────────────────
export async function login(request: LoginRequest): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify(request),
  });
}

export async function signup(request: SignupRequest): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/api/auth/signup", {
    method: "POST",
    body: JSON.stringify(request),
  });
}

export async function logout(): Promise<void> {
  await apiRequest<{ message: string }>("/api/auth/logout", { method: "POST" });
}

export async function getMe(): Promise<AuthUser> {
  return apiRequest<AuthUser>("/api/auth/me");
}

// ── Threads ──────────────────────────────────────────────────
export async function createThread(title?: string): Promise<ChatThread> {
  return apiRequest<ChatThread>("/api/threads", {
    method: "POST",
    body: JSON.stringify({ title: title || "New Chat" }),
  });
}

export async function getThreads(): Promise<ChatThread[]> {
  return apiRequest<ChatThread[]>("/api/threads");
}

export async function getThreadMessages(threadId: string): Promise<ChatMessage[]> {
  return apiRequest<ChatMessage[]>(`/api/threads/${threadId}/messages`);
}

export async function updateThread(threadId: string, data: ThreadUpdate): Promise<ChatThread> {
  return apiRequest<ChatThread>(`/api/threads/${threadId}`, {
    method: "PUT",
    body: JSON.stringify(data),
  });
}

export async function deleteThread(threadId: string): Promise<void> {
  await apiRequest<{ message: string }>(`/api/threads/${threadId}`, {
    method: "DELETE",
  });
}

// ── Google OAuth ─────────────────────────────────────────────
export function getGoogleLoginUrl(): string {
  return `${API_BASE}/api/auth/google/login`;
}

// ── Chat ─────────────────────────────────────────────────────
export async function sendChatMessage(request: ChatRequest): Promise<ChatResponse> {
  return apiRequest<ChatResponse>("/api/chat", {
    method: "POST",
    body: JSON.stringify(request),
  });
}
