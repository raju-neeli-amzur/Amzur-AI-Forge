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
  uploadAttachments,
  ingestFile,
  ragChat,
} from "../lib/api";
import type { ChatMessage, ChatThread, AuthUser, RagSource } from "../types/chat";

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

  // RAG state
  const [ragMode, setRagMode] = useState<{ attachmentId: string; filename: string } | null>(null);
  const [isIndexing, setIsIndexing] = useState(false);

  // Load threads on mount
  useEffect(() => {
    loadThreads();
  }, []);

  // Load messages when active thread changes
  useEffect(() => {
    // Clear RAG mode when switching threads — attachment is thread-specific
    setRagMode(null);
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

  const handleSend = async (message: string, files: File[] = []) => {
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
      // Upload attachments first if any
      let attachmentIds: string[] | undefined;
      if (files.length > 0) {
        const uploadResult = await uploadAttachments(threadId, files);
        attachmentIds = uploadResult.attachments.map((a) => a.id);
      }

      await sendChatMessage({
        message,
        thread_id: threadId,
        attachment_ids: attachmentIds,
      });
      // Reload messages from server to get proper attachment data
      await loadMessages(threadId);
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

  const handleIndexFile = async (attachmentId: string, filename: string) => {
    setError(null);
    setIsIndexing(true);
    try {
      await ingestFile({ attachment_id: attachmentId });
      setRagMode({ attachmentId, filename });
      // Reload messages so indexed_status updates on the attachment badge
      if (activeThreadId) {
        await loadMessages(activeThreadId);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to index file");
    } finally {
      setIsIndexing(false);
    }
  };

  const handleRagSend = async (question: string) => {
    if (!ragMode || !activeThreadId) return;
    setError(null);
    setIsLoading(true);

    const userMessage: ChatMessage = { role: "user", content: question };
    setMessages((prev) => [...prev, userMessage]);

    try {
      const result = await ragChat({
        thread_id: activeThreadId,
        attachment_id: ragMode.attachmentId,
        question,
      });

      // Build reply with sources
      let replyContent = result.reply;
      if (result.sources && result.sources.length > 0) {
        const uniquePages = [...new Set(result.sources.map((s: RagSource) => s.page))].sort(
          (a, b) => a - b
        );
        replyContent += `\n\n*Sources: pages ${uniquePages.join(", ")}*`;
      }

      const assistantMessage: ChatMessage = { role: "assistant", content: replyContent };
      setMessages((prev) => [...prev, assistantMessage]);

      // Reload from server for persistence
      await loadMessages(activeThreadId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "RAG chat failed");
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

        <MessageList
          messages={messages}
          isLoading={isLoading}
          onIndexFile={handleIndexFile}
          isIndexing={isIndexing}
        />

        {error && (
          <div className="px-4 py-2 bg-red-50 border-t border-red-200 text-red-700 text-sm">
            {error}
          </div>
        )}

        {ragMode && (
          <div className="px-4 py-2 bg-blue-50 border-t border-blue-200 flex items-center justify-between">
            <span className="text-sm text-blue-700">
              RAG mode: asking about <strong>{ragMode.filename}</strong>
            </span>
            <button
              onClick={() => setRagMode(null)}
              className="text-sm text-blue-600 hover:underline"
            >
              Exit RAG mode
            </button>
          </div>
        )}

        <InputBar
          onSend={ragMode ? handleRagSend : handleSend}
          disabled={isLoading || isIndexing}
          placeholder={ragMode ? `Ask about ${ragMode.filename}...` : undefined}
        />
      </div>
    </div>
  );
}
