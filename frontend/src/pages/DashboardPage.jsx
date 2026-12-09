import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Database,
  FolderKanban,
  HardDriveUpload,
  Plus,
  Search,
} from "lucide-react";
import { Link, useNavigate, useOutletContext } from "react-router-dom";
import { DataTable } from "../components/DataTable";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingState } from "../components/LoadingState";
import { PageHeader } from "../components/PageHeader";
import { StatCard } from "../components/StatCard";
import { StatusBadge } from "../components/StatusBadge";
import { caseService } from "../services/caseService";
import { formatUtcTimestamp } from "../utils/formatters";

export function DashboardPage() {
  const navigate = useNavigate();
  const { health } = useOutletContext();
  const [cases, setCases] = useState([]);
  const [totalCases, setTotalCases] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await caseService.listCases();
      setCases(response.items || []);
      setTotalCases(response.total ?? 0);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  const columns = [
    {
      key: "case_number",
      label: "Case ID",
      render: (row) => (
        <span className="font-mono text-xs font-semibold text-forensic-teal">
          {row.case_number}
        </span>
      ),
    },
    {
      key: "title",
      label: "Investigation",
      render: (row) => <span className="font-medium text-forensic-ink">{row.title}</span>,
    },
    {
      key: "status",
      label: "Status",
      render: (row) => <StatusBadge value={row.status} />,
    },
    {
      key: "priority",
      label: "Priority",
      render: (row) => <StatusBadge value={row.priority} />,
    },
    {
      key: "created_at",
      label: "Created (UTC)",
      render: (row) => (
        <span className="font-mono text-xs text-forensic-muted">
          {formatUtcTimestamp(row.created_at)}
        </span>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Investigation Command Dashboard"
        subtitle="Real-time case inventory from SQLite alongside module readiness status."
        breadcrumbs={[{ label: "CyberTrace AI" }, { label: "Dashboard" }]}
        actions={
          <Link
            to="/investigations/new"
            className="inline-flex items-center gap-2 rounded-lg bg-forensic-accent px-4 py-2 text-xs font-semibold text-forensic-bg transition-colors hover:bg-status-high"
          >
            <Plus className="h-4 w-4" />
            New Investigation
          </Link>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          title="Total Investigations"
          value={loading ? "…" : error ? "—" : totalCases}
          subtitle="Persisted in SQLite"
          icon={FolderKanban}
          badge={<StatusBadge value={health.state} />}
          accent="teal"
        />
        <StatCard
          title="Evidence Ingestion"
          value="Ready"
          subtitle="Manage uploads & SHA-256 in Evidence"
          icon={HardDriveUpload}
          badge={<StatusBadge value="active" label="Milestone 2" />}
          accent="blue"
        />
        <StatCard
          title="Entity Extraction"
          value="Ready"
          subtitle="Run parser pipeline in Entity Explorer"
          icon={Search}
          badge={<StatusBadge value="active" label="Milestone 3" />}
          accent="blue"
        />
        <StatCard
          title="Pattern & Report Suite"
          value="Ready"
          subtitle="Graph, Findings & PDF Reports live"
          icon={AlertTriangle}
          badge={<StatusBadge value="active" label="Live" />}
          accent="amber"
        />
      </div>

      <section className="mt-8">
        <div className="mb-3 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Database className="h-4 w-4 text-forensic-teal" />
            <h2 className="font-display text-sm font-semibold uppercase tracking-wider text-forensic-ink">
              Recent Investigations
            </h2>
          </div>
          <Link
            to="/investigations"
            className="text-xs font-medium text-forensic-accent hover:text-status-high"
          >
            View all cases →
          </Link>
        </div>

        {loading && <LoadingState message="Fetching investigations from backend..." />}
        {!loading && error && (
          <ErrorState message={error} onRetry={loadDashboard} />
        )}
        {!loading && !error && (
          <DataTable
            columns={columns}
            rows={cases.slice(0, 5)}
            onRowClick={(row) => navigate(`/cases/${row.id}`)}
            emptyState={
              <EmptyState
                icon={FolderKanban}
                title="No investigations recorded yet"
                description="Create your first forensic investigation case to verify end-to-end SQLite persistence."
                action={
                  <Link
                    to="/investigations/new"
                    className="inline-flex items-center gap-2 rounded-lg bg-forensic-accent px-4 py-2 text-xs font-semibold text-forensic-bg transition-colors hover:bg-status-high"
                  >
                    <Plus className="h-4 w-4" />
                    Create First Case
                  </Link>
                }
              />
            }
          />
        )}
      </section>
    </div>
  );
}
