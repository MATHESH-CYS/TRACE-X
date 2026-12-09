import { Loader2 } from "lucide-react";

export function LoadingState({ message = "Loading forensic data..." }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex flex-col items-center justify-center rounded-xl border border-forensic-border bg-forensic-card px-6 py-12 text-center"
    >
      <Loader2 className="h-7 w-7 animate-spin text-teal-400" />
      <p className="mt-3 text-sm font-medium text-slate-200">{message}</p>
      <p className="mt-1 text-xs text-slate-400">Querying local API endpoint...</p>
    </div>
  );
}
