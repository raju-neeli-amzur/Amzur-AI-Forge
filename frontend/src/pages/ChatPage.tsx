import { useState, useEffect } from "react";
import { MessageList } from "../components/chat/MessageList";
import { InputBar } from "../components/chat/InputBar";
import { ThreadSidebar } from "../components/chat/ThreadSidebar";
import {
  sendChatMessage,
  getThreads,
  getThreadMessages,
  createThread,
  updateThread,
  deleteThread,
  logout,
} from "../lib/api";
import type { ChatMessage, ChatThread, AuthUser } from "../types/chat";

interface ChatPageProps {
  user: AuthUser;
  onLogout: () => void;
}

export default function ChatPage({ user, onLogout }: ChatPageProps) {
  const [threads, setThreads] = useState<ChatThread[]>([]);
  const [activeThreadId, setActiveThreadId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Load threads on mount
  useEffect(() => {
    loadThreads();
  }, []);

  // Load messages when active thread changes
  useEffect(() => {
    if (activeThreadId) {
      loadMessages(activeThreadId);
    } else {
      setMessages([]);
    }
  }, [activeThreadId]);

  const loadThreads = async () => {
    try {
      const data = await getThreads();
      setThreads(data);
      if (data.length > 0 && !activeThreadId) {
        setActiveThreadId(data[0].id);
      }
    } catch {
      // Threads will be empty on first use
    }
  };

  const loadMessages = async (threadId: string) => {
    try {
      const data = await getThreadMessages(threadId);
      setMessages(data);
    } catch {
      setMessages([]);
    }
  };

  const handleNewThread = async () => {
    try {
      const thread = await createThread();
      setThreads((prev) => [thread, ...prev]);
      setActiveThreadId(thread.id);
      setMessages([]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create thread");
    }
  };

  const handleSend = async (message: string) => {
    setError(null);

    // Create a thread if none exists
    let threadId = activeThreadId;
    if (!threadId) {
      try {
        const thread = await createThread();
        setThreads((prev) => [thread, ...prev]);
        setActiveThreadId(thread.id);
        threadId = thread.id;
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to create thread");
        return;
      }
    }

    const userMessage: ChatMessage = { role: "user", content: message };
    setMessages((prev) => [...prev, userMessage]);
    setIsLoading(true);

    try {
      const response = await sendChatMessage({
        message,
        thread_id: threadId,
      });
      const assistantMessage: ChatMessage = {
        role: "assistant",
        content: response.reply,
      };
      setMessages((prev) => [...prev, assistantMessage]);
      // Refresh threads to update title/timestamp
      loadThreads();
    } catch (err) {
      const errorMessage =
        err instanceof Error ? err.message : "An unexpected error occurred";
      setError(errorMessage);
    } finally {
      setIsLoading(false);
    }
  };

  const handleRenameThread = async (threadId: string, title: string) => {
    try {
      const updated = await updateThread(threadId, { title });
      setThreads((prev) =>
        prev.map((t) => (t.id === threadId ? updated : t))
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to rename thread");
    }
  };

  const handleDeleteThread = async (threadId: string) => {
    try {
      await deleteThread(threadId);
      setThreads((prev) => prev.filter((t) => t.id !== threadId));
      if (activeThreadId === threadId) {
        setActiveThreadId(null);
        setMessages([]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete thread");
    }
  };

  const handleLogout = async () => {
    await logout();
    onLogout();
  };

  return (
    <div className="flex h-screen bg-white dark:bg-gray-900">
      <ThreadSidebar
        threads={threads}
        activeThreadId={activeThreadId}
        onSelectThread={setActiveThreadId}
        onNewThread={handleNewThread}
        onRenameThread={handleRenameThread}
        onDeleteThread={handleDeleteThread}
      />

      <div className="flex flex-col flex-1">
        <header className="border-b px-6 py-3 flex items-center justify-between">
          <h1 className="text-lg font-semibold text-gray-900 dark:text-white">
            Amzur AI Chat
          </h1>
          <div className="flex items-center gap-3">
            <span className="text-sm text-gray-600 dark:text-gray-400">
              {user.full_name}
            </span>
            <button
              onClick={handleLogout}
              className="text-sm text-red-600 hover:underline"
            >
              Logout
            </button>
          </div>
        </header>

        <MessageList messages={messages} isLoading={isLoading} />

        {error && (
          <div className="px-4 py-2 bg-red-50 border-t border-red-200 text-red-700 text-sm">
            {error}
          </div>
        )}

        <InputBar onSend={handleSend} disabled={isLoading} />
      </div>
    </div>
  );
}
