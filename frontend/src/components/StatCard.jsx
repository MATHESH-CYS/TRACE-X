export function StatCard({ title, value, subtitle, icon: Icon, badge, accent = "teal" }) {
  const accentRing =
    accent === "blue"
      ? "text-blue-400 bg-blue-500/10 border-blue-500/20"
      : accent === "amber"
      ? "text-amber-400 bg-amber-500/10 border-amber-500/20"
      : "text-teal-400 bg-teal-500/10 border-teal-500/20";

  return (
    <div className="rounded-xl border border-forensic-border bg-forensic-card p-5 transition-colors hover:border-slate-600/80">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-medium uppercase tracking-wider text-slate-400">
            {title}
          </p>
          <p className="mt-2 font-mono text-2xl font-semibold text-slate-100">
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
          <span className="text-xs text-slate-400">{subtitle}</span>
          {badge}
        </div>
      )}
    </div>
  );
}
