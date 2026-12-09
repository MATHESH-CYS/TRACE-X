import { Inbox } from "lucide-react";

export function EmptyState({
  icon: Icon = Inbox,
  title,
  description,
  badge,
  action,
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-forensic-border bg-forensic-card/80 px-6 py-12 text-center">
      <div className="rounded-xl border border-forensic-border bg-forensic-elevated p-3 text-forensic-teal">
        <Icon className="h-6 w-6" />
      </div>
      {badge && <div className="mt-3">{badge}</div>}
      <h3 className="mt-3 font-display text-base font-semibold text-forensic-ink">{title}</h3>
      {description && (
        <p className="mt-1.5 max-w-md text-sm leading-relaxed text-forensic-secondary">
          {description}
        </p>
      )}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}
