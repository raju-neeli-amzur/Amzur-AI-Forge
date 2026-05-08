interface AttachmentPreviewProps {
  files: File[];
  onRemove: (index: number) => void;
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function getFileIcon(type: string): string {
  if (type.startsWith("image/")) return "🖼️";
  if (type.startsWith("video/")) return "🎬";
  if (type === "application/pdf") return "📄";
  if (type.includes("spreadsheet") || type.includes("csv") || type.includes("excel")) return "📊";
  return "📎";
}

export function AttachmentPreview({ files, onRemove }: AttachmentPreviewProps) {
  if (files.length === 0) return null;

  return (
    <div className="flex flex-wrap gap-2 px-4 py-2 border-t border-gray-200 dark:border-gray-700">
      {files.map((file, idx) => (
        <div
          key={`${file.name}-${idx}`}
          className="flex items-center gap-2 rounded-lg bg-gray-100 dark:bg-gray-800 px-3 py-1.5 text-sm"
        >
          <span>{getFileIcon(file.type)}</span>
          <span className="max-w-32 truncate text-gray-700 dark:text-gray-300">
            {file.name}
          </span>
          <span className="text-xs text-gray-500">{formatFileSize(file.size)}</span>
          <button
            type="button"
            onClick={() => onRemove(idx)}
            className="ml-1 text-gray-400 hover:text-red-500"
            title="Remove"
          >
            ✕
          </button>
        </div>
      ))}
    </div>
  );
}
