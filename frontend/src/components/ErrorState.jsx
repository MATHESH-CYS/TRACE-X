import { AlertCircle, RefreshCw } from "lucide-react";

export function ErrorState({
  title = "Backend Request Failed",
  message,
  onRetry,
}) {
  return (
    <div
      role="alert"
      className="rounded-xl border border-status-critical/35 bg-status-critical/10 p-6"
    >
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex items-start gap-3">
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-status-critical" />
          <div>
            <h3 className="font-display text-sm font-semibold text-forensic-ink">{title}</h3>
            <p className="mt-1 text-sm text-forensic-secondary">{message}</p>
          </div>
        </div>
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex shrink-0 items-center gap-2 rounded-lg border border-status-critical/40 bg-status-critical/15 px-3 py-1.5 text-xs font-medium text-forensic-ink transition-colors hover:bg-status-critical/25"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </button>
        )}
      </div>
    </div>
  );
}
