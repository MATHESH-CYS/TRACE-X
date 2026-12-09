import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, FolderKanban, Plus, RefreshCw, Search } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { ConfirmationDialog } from "../components/ConfirmationDialog";
import { DataTable } from "../components/DataTable";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingState } from "../components/LoadingState";
import { PageHeader } from "../components/PageHeader";
import { StatusBadge } from "../components/StatusBadge";
import { useCaseContext } from "../hooks/useCaseContext";
import { useNotifications } from "../hooks/useNotifications";
import { caseService } from "../services/caseService";
import { formatUtcTimestamp } from "../utils/formatters";

const INITIAL_FORM = {
  title: "",
  case_number: "",
  priority: "medium",
  status: "open",
  lead_investigator: "",
  description: "",
};

export function InvestigationsPage() {
  const navigate = useNavigate();
  const { activeCase, setActiveCase } = useCaseContext();
  const { notify } = useNotifications();

  const [cases, setCases] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const [searchTerm, setSearchTerm] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  const [showCreateForm, setShowCreateForm] = useState(false);
  const [form, setForm] = useState(INITIAL_FORM);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState(null);

  const [pendingActiveCase, setPendingActiveCase] = useState(null);

  const fetchCases = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await caseService.listCases({
        status: statusFilter || undefined,
        search: searchTerm || undefined,
      });
      setCases(response.items || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [statusFilter, searchTerm]);

  useEffect(() => {
    fetchCases();
  }, [fetchCases]);

  const handleFieldChange = (event) => {
    const { name, value } = event.target;
    setForm((prev) => ({ ...prev, [name]: value }));
  };

  const handleCreateSubmit = async (event) => {
    event.preventDefault();
    setFormError(null);

    if (form.title.trim().length < 3) {
      setFormError("Investigation title must be at least 3 characters.");
      return;
    }

    setSubmitting(true);
    try {
      const created = await caseService.createCase({
        title: form.title.trim(),
        case_number: form.case_number.trim() || null,
        priority: form.priority,
        status: form.status,
        lead_investigator: form.lead_investigator.trim() || null,
        description: form.description.trim() || null,
      });

      setForm(INITIAL_FORM);
      setShowCreateForm(false);
      setActiveCase(created);
      notify({
        type: "success",
        title: "Investigation Created",
        message: `${created.case_number} saved to SQLite and set as active case.`,
      });
      await fetchCases();
    } catch (err) {
      setFormError(err.message);
      notify({
        type: "error",
        title: "Case Creation Failed",
        message: err.message,
      });
    } finally {
      setSubmitting(false);
    }
  };

  const columns = [
    {
      key: "case_number",
      label: "Case Number",
      render: (row) => (
        <span className="font-mono text-xs font-semibold text-forensic-teal">
          {row.case_number}
        </span>
      ),
    },
    {
      key: "title",
      label: "Title",
      render: (row) => (
        <div>
          <p className="font-medium text-forensic-ink">{row.title}</p>
          {row.lead_investigator && (
            <p className="text-xs text-forensic-muted">Lead: {row.lead_investigator}</p>
          )}
        </div>
      ),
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
    {
      key: "actions",
      label: "Context",
      render: (row) => {
        const isActive = activeCase?.id === row.id;
        return (
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              if (!isActive) {
                setPendingActiveCase(row);
              }
            }}
            className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
              isActive
                ? "border-forensic-accent/40 bg-forensic-accent/15 text-forensic-accent"
                : "border-forensic-border bg-forensic-elevated text-forensic-secondary hover:border-forensic-accent/40 hover:text-forensic-ink"
            }`}
          >
            <CheckCircle2 className="h-3.5 w-3.5" />
            {isActive ? "Active" : "Set Active"}
          </button>
        );
      },
    },
  ];

  return (
    <div>
      <PageHeader
        title="Investigations"
        subtitle="Create, search, and inspect forensic cases backed by FastAPI and SQLite."
        breadcrumbs={[
          { label: "Dashboard", to: "/" },
          { label: "Investigations" },
        ]}
        actions={
          <>
            <button
              type="button"
              onClick={fetchCases}
              className="inline-flex items-center gap-2 rounded-lg border border-forensic-border bg-forensic-card px-3.5 py-2 text-xs font-medium text-forensic-ink transition-colors hover:bg-forensic-elevated"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </button>
            <button
              type="button"
              onClick={() => setShowCreateForm((prev) => !prev)}
              className="inline-flex items-center gap-2 rounded-lg bg-forensic-accent px-4 py-2 text-xs font-semibold text-forensic-bg transition-colors hover:bg-status-high"
            >
              <Plus className="h-4 w-4" />
              {showCreateForm ? "Close Form" : "Create Case"}
            </button>
          </>
        }
      />

      {showCreateForm && (
        <form
          onSubmit={handleCreateSubmit}
          className="mb-6 rounded-xl border border-forensic-accent/35 bg-forensic-card p-5"
        >
          <div className="mb-4 flex items-center justify-between">
            <h2 className="font-display text-sm font-semibold text-forensic-ink">
              Create New Investigation Case
            </h2>
            <span className="font-mono text-[11px] text-forensic-muted">
              POST /api/v1/cases
            </span>
          </div>

          {formError && (
            <div className="mb-4 rounded-lg border border-status-critical/40 bg-status-critical/10 px-3.5 py-2.5 text-xs text-status-critical">
              {formError}
            </div>
          )}

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div className="sm:col-span-2">
              <label className="mb-1.5 block text-xs font-medium text-forensic-secondary">
                Case Title *
              </label>
              <input
                type="text"
                name="title"
                required
                value={form.title}
                onChange={handleFieldChange}
                placeholder="e.g., Workstation DNS Exfiltration Triage"
                className="w-full rounded-lg border border-forensic-border bg-forensic-bg px-3 py-2 text-sm text-forensic-ink placeholder:text-forensic-muted focus:border-forensic-accent focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-forensic-secondary">
                Case Number (optional)
              </label>
              <input
                type="text"
                name="case_number"
                value={form.case_number}
                onChange={handleFieldChange}
                placeholder="Auto-generated if blank"
                className="w-full rounded-lg border border-forensic-border bg-forensic-bg px-3 py-2 font-mono text-sm text-forensic-ink placeholder:text-forensic-muted focus:border-forensic-accent focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-forensic-secondary">
                Priority
              </label>
              <select
                name="priority"
                value={form.priority}
                onChange={handleFieldChange}
                className="w-full rounded-lg border border-forensic-border bg-forensic-bg px-3 py-2 text-sm text-forensic-ink focus:border-forensic-accent focus:outline-none"
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="critical">Critical</option>
              </select>
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-forensic-secondary">
                Status
              </label>
              <select
                name="status"
                value={form.status}
                onChange={handleFieldChange}
                className="w-full rounded-lg border border-forensic-border bg-forensic-bg px-3 py-2 text-sm text-forensic-ink focus:border-forensic-accent focus:outline-none"
              >
                <option value="open">Open</option>
                <option value="active">Active</option>
                <option value="in_review">In Review</option>
                <option value="closed">Closed</option>
                <option value="archived">Archived</option>
              </select>
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-forensic-secondary">
                Lead Investigator
              </label>
              <input
                type="text"
                name="lead_investigator"
                value={form.lead_investigator}
                onChange={handleFieldChange}
                placeholder="e.g., A. Mercer"
                className="w-full rounded-lg border border-forensic-border bg-forensic-bg px-3 py-2 text-sm text-forensic-ink placeholder:text-forensic-muted focus:border-forensic-accent focus:outline-none"
              />
            </div>

            <div className="sm:col-span-2 lg:col-span-3">
              <label className="mb-1.5 block text-xs font-medium text-forensic-secondary">
                Scope &amp; Summary
              </label>
              <textarea
                name="description"
                rows={2}
                value={form.description}
                onChange={handleFieldChange}
                placeholder="Initial incident summary, affected hosts, and triage objectives..."
                className="w-full rounded-lg border border-forensic-border bg-forensic-bg px-3 py-2 text-sm text-forensic-ink placeholder:text-forensic-muted focus:border-forensic-accent focus:outline-none"
              />
            </div>
          </div>

          <div className="mt-4 flex justify-end gap-2.5">
            <button
              type="button"
              onClick={() => setShowCreateForm(false)}
              className="rounded-lg border border-forensic-border bg-forensic-elevated px-3.5 py-2 text-xs font-medium text-forensic-ink hover:bg-forensic-border"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-lg bg-forensic-accent px-4 py-2 text-xs font-semibold text-forensic-bg transition-colors hover:bg-status-high disabled:opacity-60"
            >
              {submitting ? "Saving Case..." : "Save Investigation"}
            </button>
          </div>
        </form>
      )}

      <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative flex-1 sm:max-w-sm">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-forensic-muted" />
          <input
            type="text"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder="Search by case number, title, or investigator..."
            className="w-full rounded-lg border border-forensic-border bg-forensic-card py-2 pl-9 pr-3 text-sm text-forensic-ink placeholder:text-forensic-muted focus:border-forensic-accent focus:outline-none"
          />
        </div>
        <div className="flex items-center gap-2">
          <label htmlFor="status-filter" className="text-xs text-forensic-muted">
            Status:
          </label>
          <select
            id="status-filter"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-forensic-border bg-forensic-card px-3 py-2 text-xs text-forensic-ink focus:border-forensic-accent focus:outline-none"
          >
            <option value="">All Statuses</option>
            <option value="open">Open</option>
            <option value="active">Active</option>
            <option value="in_review">In Review</option>
            <option value="closed">Closed</option>
            <option value="archived">Archived</option>
          </select>
        </div>
      </div>

      {loading && <LoadingState message="Loading investigation cases..." />}
      {!loading && error && <ErrorState message={error} onRetry={fetchCases} />}
      {!loading && !error && (
        <DataTable
          columns={columns}
          rows={cases}
          onRowClick={(row) => navigate(`/cases/${row.id}`)}
          emptyState={
            <EmptyState
              icon={FolderKanban}
              title="No matching investigations found"
              description="Create a new investigation case or adjust your active search filters."
              action={
                <button
                  type="button"
                  onClick={() => setShowCreateForm(true)}
                  className="inline-flex items-center gap-2 rounded-lg bg-forensic-accent px-4 py-2 text-xs font-semibold text-forensic-bg hover:bg-status-high"
                >
                  <Plus className="h-4 w-4" />
                  Create Case
                </button>
              }
            />
          }
        />
      )}

      <ConfirmationDialog
        open={Boolean(pendingActiveCase)}
        title="Switch Active Case Context"
        message={
          pendingActiveCase
            ? `Set "${pendingActiveCase.case_number} — ${pendingActiveCase.title}" as your active investigation workspace context?`
            : ""
        }
        confirmLabel="Set Active Case"
        onCancel={() => setPendingActiveCase(null)}
        onConfirm={() => {
          if (pendingActiveCase) {
            setActiveCase(pendingActiveCase);
            notify({
              type: "info",
              title: "Active Case Updated",
              message: `Workspace scoped to ${pendingActiveCase.case_number}.`,
            });
          }
          setPendingActiveCase(null);
        }}
      />
    </div>
  );
}
