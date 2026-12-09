import { formatStatusLabel } from "../utils/formatters";

const VARIANT_STYLES = {
  open: "bg-sky-500/10 text-sky-300 border-sky-500/30",
  active: "bg-emerald-500/10 text-emerald-300 border-emerald-500/30",
  in_review: "bg-amber-500/10 text-amber-300 border-amber-500/30",
  closed: "bg-slate-500/15 text-slate-300 border-slate-500/30",
  archived: "bg-slate-700/30 text-slate-400 border-slate-600/40",
  low: "bg-slate-500/15 text-slate-300 border-slate-500/30",
  medium: "bg-blue-500/10 text-blue-300 border-blue-500/30",
  high: "bg-amber-500/10 text-amber-300 border-amber-500/30",
  critical: "bg-rose-500/15 text-rose-300 border-rose-500/40",
  healthy: "bg-emerald-500/10 text-emerald-300 border-emerald-500/30",
  degraded: "bg-amber-500/10 text-amber-300 border-amber-500/30",
  offline: "bg-rose-500/15 text-rose-300 border-rose-500/40",
  checking: "bg-slate-500/15 text-slate-300 border-slate-500/30",
  planned: "bg-teal-500/10 text-teal-300 border-teal-500/30",
  stored: "bg-sky-500/10 text-sky-300 border-sky-500/30",
  uploaded: "bg-emerald-500/10 text-emerald-300 border-emerald-500/30",
  failed: "bg-rose-500/15 text-rose-300 border-rose-500/40",
  verified: "bg-emerald-500/10 text-emerald-300 border-emerald-500/30",
  mismatch: "bg-rose-500/15 text-rose-300 border-rose-500/40",
  missing: "bg-amber-500/15 text-amber-300 border-amber-500/40",
  duplicate: "bg-amber-500/10 text-amber-300 border-amber-500/30",
  parsed: "bg-emerald-500/10 text-emerald-300 border-emerald-500/30",
  processed: "bg-emerald-500/10 text-emerald-300 border-emerald-500/30",
  skipped: "bg-slate-500/15 text-slate-300 border-slate-500/30",
  running: "bg-sky-500/10 text-sky-300 border-sky-500/30",
  completed: "bg-emerald-500/10 text-emerald-300 border-emerald-500/30",
  completed_with_errors: "bg-amber-500/10 text-amber-300 border-amber-500/30",
  email: "bg-sky-500/10 text-sky-300 border-sky-500/30",
  ip: "bg-teal-500/10 text-teal-300 border-teal-500/30",
  url: "bg-indigo-500/10 text-indigo-300 border-indigo-500/30",
  phone: "bg-amber-500/10 text-amber-300 border-amber-500/30",
  transaction_id: "bg-rose-500/10 text-rose-300 border-rose-500/30",
  exact_tz: "bg-emerald-500/10 text-emerald-300 border-emerald-500/30",
  ambiguous_no_timezone: "bg-amber-500/10 text-amber-300 border-amber-500/30",
  ambiguous_format: "bg-amber-500/10 text-amber-300 border-amber-500/30",
  invalid: "bg-rose-500/15 text-rose-300 border-rose-500/40",
};

export function StatusBadge({ value, label, className = "" }) {
  const key = String(value || "").toLowerCase();
  const style =
    VARIANT_STYLES[key] || "bg-slate-500/15 text-slate-300 border-slate-500/30";

  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium tracking-wide ${style} ${className}`}
    >
      {label || formatStatusLabel(value)}
    </span>
  );
}
