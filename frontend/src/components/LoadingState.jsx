import { Loader2 } from "lucide-react";

export function LoadingState({ message = "Loading forensic data..." }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex flex-col items-center justify-center rounded-xl border border-forensic-border bg-forensic-card px-6 py-12 text-center"
    >
      <Loader2 className="h-7 w-7 animate-spin text-forensic-teal" />
      <p className="mt-3 text-sm font-medium text-forensic-ink">{message}</p>
      <p className="mt-1 text-xs text-forensic-muted">Querying local API endpoint...</p>
    </div>
  );
}
