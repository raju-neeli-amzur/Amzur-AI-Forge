export interface ChatMessage {
  id?: string;
  role: "user" | "assistant";
  content: string;
  created_at?: string;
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
