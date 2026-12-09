import { RefreshCw, Server, ShieldCheck } from "lucide-react";
import { useOutletContext } from "react-router-dom";
import { PageHeader } from "../components/PageHeader";
import { StatusBadge } from "../components/StatusBadge";
import { API_BASE_URL } from "../services/api";
import { formatUtcTimestamp } from "../utils/formatters";

export function SettingsPage() {
  const { health, refreshHealth } = useOutletContext();

  return (
    <div>
      <PageHeader
        title="Settings & System Information"
        subtitle="Inspect frontend API integration settings, live backend health, and platform stack."
        breadcrumbs={[
          { label: "Dashboard", to: "/" },
          { label: "Settings / About" },
        ]}
        actions={
          <button
            type="button"
            onClick={refreshHealth}
            className="inline-flex items-center gap-2 rounded-lg border border-forensic-border bg-forensic-card px-3.5 py-2 text-xs font-medium text-forensic-ink hover:bg-forensic-elevated"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Probe Backend Health
          </button>
        }
      />

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-forensic-border bg-forensic-card p-6">
          <div className="mb-4 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Server className="h-4 w-4 text-forensic-teal" />
              <h2 className="font-display text-sm font-semibold text-forensic-ink">
                Backend API Connectivity
              </h2>
            </div>
            <StatusBadge value={health.state} />
          </div>

          <dl className="space-y-3 text-xs">
            <div className="flex flex-col justify-between gap-1 border-b border-forensic-border/70 pb-2.5 sm:flex-row">
              <dt className="text-forensic-muted">Configured Base URL</dt>
              <dd className="font-mono text-forensic-teal">{API_BASE_URL}</dd>
            </div>
            <div className="flex flex-col justify-between gap-1 border-b border-forensic-border/70 pb-2.5 sm:flex-row">
              <dt className="text-forensic-muted">Service Name</dt>
              <dd className="text-forensic-ink">{health.data?.service || "—"}</dd>
            </div>
            <div className="flex flex-col justify-between gap-1 border-b border-forensic-border/70 pb-2.5 sm:flex-row">
              <dt className="text-forensic-muted">API Version</dt>
              <dd className="font-mono text-forensic-ink">{health.data?.version || "—"}</dd>
            </div>
            <div className="flex flex-col justify-between gap-1 border-b border-forensic-border/70 pb-2.5 sm:flex-row">
              <dt className="text-forensic-muted">SQLite Database</dt>
              <dd className="font-mono text-forensic-ink">
                {health.data?.database || (health.error ? "unreachable" : "—")}
              </dd>
            </div>
            <div className="flex flex-col justify-between gap-1 sm:flex-row">
              <dt className="text-forensic-muted">Last Health Probe</dt>
              <dd className="font-mono text-forensic-secondary">
                {formatUtcTimestamp(health.data?.timestamp)}
              </dd>
            </div>
          </dl>

          {health.error && (
            <div className="mt-4 rounded-lg border border-status-critical/35 bg-status-critical/10 p-3 text-xs text-status-critical">
              {health.error}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-forensic-border bg-forensic-card p-6">
          <div className="mb-4 flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-forensic-blue" />
            <h2 className="font-display text-sm font-semibold text-forensic-ink">
              Architecture &amp; Stack (Milestone 1)
            </h2>
          </div>

          <dl className="space-y-3 text-xs">
            <div className="flex flex-col justify-between gap-1 border-b border-forensic-border/70 pb-2.5 sm:flex-row">
              <dt className="text-forensic-muted">Frontend Shell</dt>
              <dd className="text-forensic-ink">React + Vite + Tailwind CSS + React Router</dd>
            </div>
            <div className="flex flex-col justify-between gap-1 border-b border-forensic-border/70 pb-2.5 sm:flex-row">
              <dt className="text-forensic-muted">HTTP Integration</dt>
              <dd className="text-forensic-ink">Centralized Axios Client (`services/api.js`)</dd>
            </div>
            <div className="flex flex-col justify-between gap-1 border-b border-forensic-border/70 pb-2.5 sm:flex-row">
              <dt className="text-forensic-muted">Visualization Ready</dt>
              <dd className="text-forensic-ink">React Flow (@xyflow/react) &amp; Recharts</dd>
            </div>
            <div className="flex flex-col justify-between gap-1 border-b border-forensic-border/70 pb-2.5 sm:flex-row">
              <dt className="text-forensic-muted">Backend API</dt>
              <dd className="text-forensic-ink">FastAPI + Pydantic v2 (/api/v1)</dd>
            </div>
            <div className="flex flex-col justify-between gap-1 sm:flex-row">
              <dt className="text-forensic-muted">Persistence</dt>
              <dd className="text-forensic-ink">SQLite + SQLAlchemy 2.x (UUID &amp; UTC-aware)</dd>
            </div>
          </dl>
        </div>
      </div>
    </div>
  );
}
