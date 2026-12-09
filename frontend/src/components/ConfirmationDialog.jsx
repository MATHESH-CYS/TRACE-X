import { AlertTriangle, X } from "lucide-react";

export function ConfirmationDialog({
  open,
  title,
  message,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  onConfirm,
  onCancel,
}) {
  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-dialog-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm"
    >
      <div className="w-full max-w-md rounded-xl border border-forensic-border bg-forensic-card p-6 shadow-2xl">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="rounded-lg border border-forensic-accent/35 bg-forensic-accent/10 p-2 text-forensic-accent">
              <AlertTriangle className="h-4 w-4" />
            </div>
            <h2 id="confirm-dialog-title" className="font-display text-base font-semibold text-forensic-ink">
              {title}
            </h2>
          </div>
          <button
            type="button"
            onClick={onCancel}
            aria-label="Close dialog"
            className="rounded-md p-1 text-forensic-muted transition-colors hover:bg-forensic-elevated hover:text-forensic-ink"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <p className="mt-3 text-sm leading-relaxed text-forensic-secondary">{message}</p>

        <div className="mt-6 flex justify-end gap-2.5">
          <button
            type="button"
            onClick={onCancel}
            className="rounded-lg border border-forensic-border bg-forensic-elevated px-3.5 py-2 text-xs font-medium text-forensic-ink transition-colors hover:bg-forensic-border"
          >
            {cancelLabel}
          </button>
          <button
            type="button"
            onClick={onConfirm}
            className="rounded-lg bg-forensic-accent px-3.5 py-2 text-xs font-semibold text-forensic-bg transition-colors hover:bg-status-high"
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
