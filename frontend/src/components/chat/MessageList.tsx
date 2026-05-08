import { MarkdownRenderer } from "./MarkdownRenderer";
import { MessageAttachments } from "../attachments/MessageAttachments";
import type { ChatMessage } from "../../types/chat";

interface MessageListProps {
  messages: ChatMessage[];
  isLoading: boolean;
  onIndexFile?: (attachmentId: string, filename: string) => void;
  isIndexing?: boolean;
}

export function MessageList({ messages, isLoading, onIndexFile, isIndexing }: MessageListProps) {
  return (
    <div className="flex-1 overflow-y-auto p-4 space-y-4">
      {messages.length === 0 && (
        <p className="text-center text-gray-400 mt-20">
          Send a message to start the conversation.
        </p>
      )}
      {messages.map((msg, idx) => (
        <div
          key={idx}
          className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
        >
          <div
            className={`max-w-2xl rounded-lg px-4 py-2 text-justify ${
              msg.role === "user"
                ? "bg-blue-600 text-white"
                : "bg-gray-100 text-gray-900 dark:bg-gray-800 dark:text-gray-100"
            }`}
          >
            {msg.role === "assistant" ? (
              <MarkdownRenderer content={msg.content} />
            ) : (
              <p>{msg.content}</p>
            )}
            {msg.attachments && msg.attachments.length > 0 && (
              <MessageAttachments
                attachments={msg.attachments}
                onIndexFile={onIndexFile}
                isIndexing={isIndexing}
              />
            )}
          </div>
        </div>
      ))}
      {isLoading && (
        <div className="flex justify-start">
          <div className="bg-gray-100 dark:bg-gray-800 rounded-lg px-4 py-2 text-gray-500">
            Thinking...
          </div>
        </div>
      )}
    </div>
  );
}
