import type { MessageAttachment } from "../../types/chat";

interface MessageAttachmentsProps {
  attachments: MessageAttachment[];
  onIndexFile?: (attachmentId: string, filename: string) => void;
  isIndexing?: boolean;
}

const INDEXABLE_TYPES = new Set(["pdf", "spreadsheet", "text", "code"]);

function getFileIcon(type: string): string {
  if (type === "image" || type === "generated_image") return "🖼️";
  if (type === "video") return "🎬";
  if (type === "pdf") return "📄";
  if (type === "spreadsheet") return "📊";
  if (type === "code") return "💻";
  return "📎";
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function getAttachmentFileUrl(id: string): string {
  return `/api/attachments/${id}/file`;
}

export function MessageAttachments({ attachments, onIndexFile, isIndexing }: MessageAttachmentsProps) {
  if (!attachments || attachments.length === 0) return null;

  const mediaAttachments = attachments.filter(
    (a) => a.attachment_type === "video" || a.attachment_type === "image" || a.attachment_type === "generated_image"
  );
  const otherAttachments = attachments.filter(
    (a) => a.attachment_type !== "video" && a.attachment_type !== "image" && a.attachment_type !== "generated_image"
  );

  return (
    <div className="mt-2 pt-2 border-t border-gray-200 dark:border-gray-600 space-y-2">
      {mediaAttachments.map((att) => (
        <div key={att.id}>
          {att.attachment_type === "video" ? (
            <div className="rounded overflow-hidden max-w-sm">
              <video
                controls
                preload="metadata"
                className="w-full rounded"
                src={getAttachmentFileUrl(att.id)}
              >
                Your browser does not support the video tag.
              </video>
              <div className="flex items-center gap-1.5 mt-1 text-xs text-gray-500 dark:text-gray-400">
                <span>{getFileIcon("video")}</span>
                <span className="truncate max-w-48">{att.original_filename}</span>
                <span>{formatFileSize(att.file_size)}</span>
              </div>
            </div>
          ) : att.attachment_type === "generated_image" ? (
            <div className="rounded overflow-hidden max-w-sm">
              <img
                src={getAttachmentFileUrl(att.id)}
                alt="Generated image"
                className="w-full rounded"
                loading="lazy"
              />
              <div className="flex items-center justify-between mt-1">
                <div className="flex items-center gap-1.5 text-xs text-gray-500 dark:text-gray-400">
                  <span>✨</span>
                  <span>AI Generated</span>
                  <span>{formatFileSize(att.file_size)}</span>
                </div>
                <a
                  href={getAttachmentFileUrl(att.id)}
                  download={att.original_filename}
                  className="text-xs text-blue-500 hover:text-blue-700 dark:text-blue-400 dark:hover:text-blue-300"
                >
                  Download
                </a>
              </div>
            </div>
          ) : (
            <div className="rounded overflow-hidden max-w-xs">
              <img
                src={getAttachmentFileUrl(att.id)}
                alt={att.original_filename}
                className="w-full rounded"
                loading="lazy"
              />
              <div className="flex items-center gap-1.5 mt-1 text-xs text-gray-500 dark:text-gray-400">
                <span>{getFileIcon("image")}</span>
                <span className="truncate max-w-48">{att.original_filename}</span>
                <span>{formatFileSize(att.file_size)}</span>
              </div>
            </div>
          )}
        </div>
      ))}
      {otherAttachments.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {otherAttachments.map((att) => (
            <div
              key={att.id}
              className="flex items-center gap-1.5 rounded bg-gray-200 dark:bg-gray-700 px-2 py-1 text-xs"
            >
              <span>{getFileIcon(att.attachment_type)}</span>
              <span className="max-w-28 truncate">{att.original_filename}</span>
              <span className="text-gray-500 dark:text-gray-400">
                {formatFileSize(att.file_size)}
              </span>
              {INDEXABLE_TYPES.has(att.attachment_type) && onIndexFile && (
                <button
                  onClick={() => onIndexFile(att.id, att.original_filename)}
                  disabled={isIndexing}
                  className={`ml-1 px-1.5 py-0.5 text-white rounded disabled:opacity-50 disabled:cursor-not-allowed ${
                    att.indexed_status === "indexed"
                      ? "bg-green-500 hover:bg-green-600"
                      : "bg-blue-500 hover:bg-blue-600"
                  }`}
                >
                  {isIndexing ? "Indexing..." : att.indexed_status === "indexed" ? "Ask File ✓" : "Ask File"}
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
