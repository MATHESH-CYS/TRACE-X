import { useCallback, useEffect, useState } from "react";
import { ArrowLeft, CheckCircle2, Clock, User } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { ErrorState } from "../components/ErrorState";
import { LoadingState } from "../components/LoadingState";
import { PageHeader } from "../components/PageHeader";
import { StatusBadge } from "../components/StatusBadge";
import { useCaseContext } from "../hooks/useCaseContext";
import { useNotifications } from "../hooks/useNotifications";
import { caseService } from "../services/caseService";
import { formatUtcTimestamp } from "../utils/formatters";

const MODULE_READINESS = [
  {
    name: "Evidence Management",
    status: "active",
    label: "Live",
    description: "Upload TXT/LOG/CSV/JSON artifacts and verify SHA-256 integrity.",
    route: "/evidence",
  },
  {
    name: "Entity Explorer",
    status: "active",
    label: "Live",
    description: "Parse uploaded evidence and explore normalized entities & occurrences.",
    route: "/entities",
  },
  {
    name: "Event Timeline",
    status: "active",
    label: "Live",
    description: "Inspect chronological UTC events and timestamp quality flags.",
    route: "/timeline",
  },
  {
    name: "Relationship Graph",
    status: "active",
    label: "Live",
    description: "Explore NetworkX entity-to-evidence links in React Flow.",
    route: "/graph",
  },
];

export function CaseDetailsPage() {
  const { caseId } = useParams();
  const { activeCase, setActiveCase } = useCaseContext();
  const { notify } = useNotifications();

  const [caseRecord, setCaseRecord] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const loadCase = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await caseService.getCaseById(caseId);
      setCaseRecord(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [caseId]);

  useEffect(() => {
    loadCase();
  }, [loadCase]);

  const isCurrentActive = activeCase?.id === caseRecord?.id;

  return (
    <div>
      <PageHeader
        title={caseRecord ? `${caseRecord.case_number} — ${caseRecord.title}` : "Case Details"}
        subtitle="Case metadata retrieved directly from FastAPI /api/v1/cases/{case_id}."
        breadcrumbs={[
          { label: "Dashboard", to: "/" },
          { label: "Investigations", to: "/investigations" },
          { label: caseRecord?.case_number || "Case Details" },
        ]}
        actions={
          <div className="flex items-center gap-2.5">
            <Link
              to="/investigations"
              className="inline-flex items-center gap-2 rounded-lg border border-forensic-border bg-forensic-card px-3.5 py-2 text-xs font-medium text-slate-200 hover:bg-forensic-elevated"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              All Cases
            </Link>
            {caseRecord && (
              <button
                type="button"
                onClick={() => {
                  setActiveCase(caseRecord);
                  notify({
                    type: "success",
                    title: "Active Case Set",
                    message: `Workspace context switched to ${caseRecord.case_number}.`,
                  });
                }}
                className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-xs font-semibold transition-colors ${
                  isCurrentActive
                    ? "border border-teal-500/40 bg-teal-500/15 text-teal-300"
                    : "bg-teal-500 text-slate-950 hover:bg-teal-400"
                }`}
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                {isCurrentActive ? "Active Case" : "Set as Active Case"}
              </button>
            )}
          </div>
        }
      />

      {loading && <LoadingState message="Loading case record..." />}
      {!loading && error && <ErrorState message={error} onRetry={loadCase} />}
      {!loading && !error && caseRecord && (
        <div className="space-y-6">
          <div className="rounded-xl border border-forensic-border bg-forensic-card p-6">
            <div className="flex flex-wrap items-center gap-3 border-b border-forensic-border pb-4">
              <StatusBadge value={caseRecord.status} />
              <StatusBadge value={caseRecord.priority} />
              <span className="font-mono text-xs text-slate-400">
                UUID: {caseRecord.id}
              </span>
            </div>

            <div className="mt-5 grid gap-6 md:grid-cols-3">
              <div className="md:col-span-2">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Investigation Scope
                </h2>
                <p className="mt-2 whitespace-pre-line text-sm leading-relaxed text-slate-200">
                  {caseRecord.description || "No investigation scope description provided."}
                </p>
              </div>

              <div className="space-y-3 rounded-lg border border-forensic-border bg-forensic-surface p-4">
                <div className="flex items-center gap-2 text-xs text-slate-300">
                  <User className="h-3.5 w-3.5 text-teal-400" />
                  <span className="text-slate-400">Lead:</span>
                  <span>{caseRecord.lead_investigator || "Unassigned"}</span>
                </div>
                <div className="flex items-center gap-2 text-xs text-slate-300">
                  <Clock className="h-3.5 w-3.5 text-teal-400" />
                  <span className="text-slate-400">Created:</span>
                  <span className="font-mono">{formatUtcTimestamp(caseRecord.created_at)}</span>
                </div>
                <div className="flex items-center gap-2 text-xs text-slate-300">
                  <Clock className="h-3.5 w-3.5 text-blue-400" />
                  <span className="text-slate-400">Updated:</span>
                  <span className="font-mono">{formatUtcTimestamp(caseRecord.updated_at)}</span>
                </div>
              </div>
            </div>
          </div>

          <div>
            <h2 className="mb-3 text-sm font-semibold uppercase tracking-wider text-slate-300">
              Case Analysis Modules
            </h2>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {MODULE_READINESS.map((mod) => (
                <Link
                  key={mod.name}
                  to={mod.route}
                  className="rounded-xl border border-forensic-border bg-forensic-card p-4 transition-colors hover:border-slate-600"
                >
                  <div className="flex items-center justify-between">
                    <p className="text-sm font-medium text-slate-100">{mod.name}</p>
                    <StatusBadge value={mod.status} label={mod.label} />
                  </div>
                  <p className="mt-2 text-xs text-slate-400">
                    {mod.description}
                  </p>
                </Link>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
