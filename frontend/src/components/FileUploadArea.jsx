import { useRef, useState } from "react";
import { FileText, Lock, Trash2, UploadCloud, X } from "lucide-react";
import { formatBytes } from "../utils/formatters";

const ACCEPTED_EXTENSIONS = ".txt,.log,.csv,.json";

export function FileUploadArea({
  disabled = false,
  selectedFiles = [],
  onAddFiles,
  onRemoveFile,
  onClearFiles,
  onUpload,
  uploading = false,
  uploadProgress = null,
}) {
  const inputRef = useRef(null);
  const [isDragging, setIsDragging] = useState(false);

  const handleFilesIncoming = (fileList) => {
    if (disabled || uploading || !fileList || fileList.length === 0) return;
    onAddFiles?.(Array.from(fileList));
  };

  const handleDrop = (event) => {
    event.preventDefault();
    setIsDragging(false);
    handleFilesIncoming(event.dataTransfer?.files);
  };

  const handleDragOver = (event) => {
    event.preventDefault();
    if (!disabled && !uploading) {
      setIsDragging(true);
    }
  };

  const handleDragLeave = (event) => {
    event.preventDefault();
    setIsDragging(false);
  };

  return (
    <div className="space-y-4">
      <div
        onDrop={handleDrop}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        aria-disabled={disabled}
        className={`rounded-xl border border-dashed p-7 text-center transition-colors ${
          disabled
            ? "cursor-not-allowed border-forensic-border bg-forensic-surface/60 opacity-75"
            : isDragging
            ? "border-forensic-teal bg-forensic-teal/10"
            : "border-forensic-border bg-forensic-card hover:border-forensic-accent/60"
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          multiple
          accept={ACCEPTED_EXTENSIONS}
          disabled={disabled || uploading}
          onChange={(e) => {
            handleFilesIncoming(e.target.files);
            e.target.value = "";
          }}
          className="hidden"
        />

        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl border border-forensic-border bg-forensic-elevated">
          {disabled ? (
            <Lock className="h-5 w-5 text-status-medium" />
          ) : (
            <UploadCloud className="h-5 w-5 text-forensic-teal" />
          )}
        </div>

        <h3 className="mt-3 font-display text-sm font-semibold text-forensic-ink">
          {disabled
            ? "Select an Investigation Case to Enable Upload"
            : "Drop Forensic Evidence Files Here"}
        </h3>
        <p className="mx-auto mt-1 max-w-lg text-xs leading-relaxed text-forensic-secondary">
          Supports multi-file ingestion for <span className="font-mono text-forensic-ink">TXT</span>,{" "}
          <span className="font-mono text-forensic-ink">LOG</span>,{" "}
          <span className="font-mono text-forensic-ink">CSV</span>, and{" "}
          <span className="font-mono text-forensic-ink">JSON</span> artifacts. Files are stored
          unmodified outside the web root with SHA-256 verification.
        </p>

        <div className="mt-4 flex flex-wrap items-center justify-center gap-2.5">
          <button
            type="button"
            disabled={disabled || uploading}
            onClick={() => inputRef.current?.click()}
            className="inline-flex items-center gap-2 rounded-lg border border-forensic-border bg-forensic-elevated px-4 py-2 text-xs font-medium text-forensic-ink transition-colors hover:border-forensic-teal/50 hover:bg-forensic-border disabled:cursor-not-allowed disabled:opacity-50"
          >
            <UploadCloud className="h-3.5 w-3.5 text-forensic-teal" />
            Select Evidence Files
          </button>
        </div>
      </div>

      {selectedFiles.length > 0 && (
        <div className="rounded-xl border border-forensic-border bg-forensic-card p-4">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h4 className="font-display text-xs font-semibold uppercase tracking-wider text-forensic-ink">
                Staged Files ({selectedFiles.length})
              </h4>
              <p className="text-[11px] text-forensic-muted">
                Review filenames and sizes before ingesting into controlled storage.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={uploading}
                onClick={onClearFiles}
                className="inline-flex items-center gap-1.5 rounded-lg border border-forensic-border bg-forensic-elevated px-3 py-1.5 text-xs font-medium text-forensic-secondary hover:text-forensic-ink disabled:opacity-50"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Clear
              </button>
              <button
                type="button"
                disabled={disabled || uploading}
                onClick={onUpload}
                className="inline-flex items-center gap-1.5 rounded-lg bg-forensic-accent px-4 py-1.5 text-xs font-semibold text-forensic-bg transition-colors hover:bg-status-high disabled:cursor-not-allowed disabled:opacity-60"
              >
                <UploadCloud className="h-3.5 w-3.5" />
                {uploading ? "Uploading..." : `Upload ${selectedFiles.length} File(s)`}
              </button>
            </div>
          </div>

          {uploading && uploadProgress !== null && (
            <div className="mb-3">
              <div className="mb-1 flex items-center justify-between text-[11px] text-forensic-secondary">
                <span>Uploading batch to FastAPI...</span>
                <span className="font-mono">{uploadProgress}%</span>
              </div>
              <div className="h-2 w-full overflow-hidden rounded-full bg-forensic-bg">
                <div
                  className="h-full bg-forensic-teal transition-all duration-150"
                  style={{ width: `${uploadProgress}%` }}
                />
              </div>
            </div>
          )}

          <ul className="divide-y divide-forensic-border/70 rounded-lg border border-forensic-border bg-forensic-surface">
            {selectedFiles.map((file, idx) => (
              <li
                key={`${file.name}-${file.size}-${idx}`}
                className="flex items-center justify-between gap-3 px-3.5 py-2.5 text-xs"
              >
                <div className="flex min-w-0 items-center gap-2.5">
                  <FileText className="h-4 w-4 shrink-0 text-forensic-teal" />
                  <span className="truncate font-medium text-forensic-ink">{file.name}</span>
                </div>
                <div className="flex shrink-0 items-center gap-3">
                  <span className="font-mono text-forensic-muted">{formatBytes(file.size)}</span>
                  <button
                    type="button"
                    disabled={uploading}
                    onClick={() => onRemoveFile?.(idx)}
                    aria-label={`Remove ${file.name}`}
                    className="rounded p-1 text-forensic-muted hover:bg-forensic-elevated hover:text-status-critical disabled:opacity-50"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
