export function StatCard({ title, value, subtitle, icon: Icon, badge, accent = "teal" }) {
  const accentRing =
    accent === "blue"
      ? "text-forensic-blue bg-forensic-blue/10 border-forensic-blue/25"
      : accent === "amber"
      ? "text-forensic-accent bg-forensic-accent/10 border-forensic-accent/25"
      : "text-forensic-teal bg-forensic-teal/10 border-forensic-teal/25";

  return (
    <div className="rounded-xl border border-forensic-border bg-forensic-card p-5 transition-colors hover:border-forensic-accent/40">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-medium uppercase tracking-wider text-forensic-secondary">
            {title}
          </p>
          <p className="mt-2 font-mono text-2xl font-semibold text-forensic-ink">
            {value}
          </p>
        </div>
        {Icon && (
          <div className={`rounded-lg border p-2.5 ${accentRing}`}>
            <Icon className="h-5 w-5" />
          </div>
        )}
      </div>
      {(subtitle || badge) && (
        <div className="mt-3 flex items-center justify-between gap-2 border-t border-forensic-border/70 pt-3">
          <span className="text-xs text-forensic-muted">{subtitle}</span>
          {badge}
        </div>
      )}
    </div>
  );
}
