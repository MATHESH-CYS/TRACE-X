import { formatStatusLabel } from "../utils/formatters";

const VARIANT_STYLES = {
  open: "bg-status-info/10 text-status-info border-status-info/30",
  active: "bg-status-success/10 text-status-success border-status-success/30",
  in_review: "bg-status-medium/10 text-status-medium border-status-medium/30",
  closed: "bg-forensic-elevated text-forensic-secondary border-forensic-border",
  archived: "bg-forensic-elevated text-forensic-muted border-forensic-border",
  low: "bg-status-success/10 text-status-success border-status-success/30",
  medium: "bg-status-medium/10 text-status-medium border-status-medium/30",
  high: "bg-status-high/15 text-status-high border-status-high/35",
  critical: "bg-status-critical/15 text-status-critical border-status-critical/40",
  healthy: "bg-status-success/10 text-status-success border-status-success/30",
  degraded: "bg-status-medium/10 text-status-medium border-status-medium/30",
  offline: "bg-status-critical/15 text-status-critical border-status-critical/40",
  checking: "bg-forensic-elevated text-forensic-secondary border-forensic-border",
  planned: "bg-forensic-teal/10 text-forensic-teal border-forensic-teal/30",
  stored: "bg-status-info/10 text-status-info border-status-info/30",
  uploaded: "bg-status-success/10 text-status-success border-status-success/30",
  failed: "bg-status-critical/15 text-status-critical border-status-critical/40",
  verified: "bg-status-success/10 text-status-success border-status-success/30",
  mismatch: "bg-status-critical/15 text-status-critical border-status-critical/40",
  missing: "bg-status-high/15 text-status-high border-status-high/35",
  duplicate: "bg-status-medium/10 text-status-medium border-status-medium/30",
  parsed: "bg-status-success/10 text-status-success border-status-success/30",
  processed: "bg-status-success/10 text-status-success border-status-success/30",
  skipped: "bg-forensic-elevated text-forensic-secondary border-forensic-border",
  running: "bg-status-info/10 text-status-info border-status-info/30",
  completed: "bg-status-success/10 text-status-success border-status-success/30",
  completed_with_errors: "bg-status-medium/10 text-status-medium border-status-medium/30",
  email: "bg-status-info/10 text-forensic-blue border-forensic-blue/30",
  ip: "bg-forensic-teal/10 text-forensic-teal border-forensic-teal/30",
  url: "bg-forensic-accent/10 text-forensic-accent border-forensic-accent/30",
  phone: "bg-status-medium/10 text-status-medium border-status-medium/30",
  transaction_id: "bg-status-critical/10 text-status-critical border-status-critical/35",
  exact_tz: "bg-status-success/10 text-status-success border-status-success/30",
  ambiguous_no_timezone: "bg-status-medium/10 text-status-medium border-status-medium/30",
  ambiguous_format: "bg-status-medium/10 text-status-medium border-status-medium/30",
  invalid: "bg-status-critical/15 text-status-critical border-status-critical/40",
  not_downloaded: "bg-forensic-elevated text-forensic-muted border-forensic-border",
  processed_sample: "bg-forensic-teal/10 text-forensic-teal border-forensic-teal/30",
  processed_raw: "bg-status-success/10 text-status-success border-status-success/30",
  available: "bg-status-success/10 text-status-success border-status-success/30",
  unavailable: "bg-status-medium/10 text-status-medium border-status-medium/30",
  research_dataset: "bg-forensic-blue/10 text-forensic-blue border-forensic-blue/30",
  synthetic_dataset: "bg-forensic-accent/10 text-forensic-accent border-forensic-accent/30",
  experimental_ai: "bg-status-medium/10 text-status-medium border-status-medium/30",
  deterministic: "bg-forensic-teal/10 text-forensic-teal border-forensic-teal/30",
};

export function StatusBadge({ value, label, className = "" }) {
  const key = String(value || "").toLowerCase();
  const style =
    VARIANT_STYLES[key] ||
    "bg-forensic-elevated text-forensic-secondary border-forensic-border";

  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium tracking-wide ${style} ${className}`}
    >
      {label || formatStatusLabel(value)}
    </span>
  );
}
