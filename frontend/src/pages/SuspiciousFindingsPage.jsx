import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  FileCode2,
  Gauge,
  RefreshCw,
  Search,
  ShieldAlert,
  X,
} from "lucide-react";
import { Link } from "react-router-dom";
import { DataTable } from "../components/DataTable";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingState } from "../components/LoadingState";
import { PageHeader } from "../components/PageHeader";
import { StatCard } from "../components/StatCard";
import { StatusBadge } from "../components/StatusBadge";
import { useCaseContext } from "../hooks/useCaseContext";
import { useNotifications } from "../hooks/useNotifications";
import { analysisService } from "../services/analysisService";
import { caseService } from "../services/caseService";
import { formatUtcTimestamp } from "../utils/formatters";

const SEVERITY_FILTERS = [
  { value: "", label: "All Severities" },
  { value: "HIGH", label: "HIGH" },
  { value: "MEDIUM", label: "MEDIUM" },
  { value: "LOW", label: "LOW" },
];

export function SuspiciousFindingsPage() {
  const { activeCase, setActiveCase } = useCaseContext();
  const { notify } = useNotifications();

  const [cases, setCases] = useState([]);
  const [casesLoading, setCasesLoading] = useState(true);

  const [findingsData, setFindingsData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const [severityFilter, setSeverityFilter] = useState("");
  const [ruleFilter, setRuleFilter] = useState("");
  const [searchTerm, setSearchTerm] = useState("");

  const [selectedFinding, setSelectedFinding] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const [sourceRecords, setSourceRecords] = useState(null);
  const [recordsLoading, setRecordsLoading] = useState(false);
  const [highlightedRecordId, setHighlightedRecordId] = useState(null);

  const loadCases = useCallback(async () => {
    setCasesLoading(true);
    try {
      const resp = await caseService.listCases();
      setCases(resp.items || []);
    } catch {
      // Graceful fallback
    } finally {
      setCasesLoading(false);
    }
  }, []);

  const loadFindings = useCallback(async () => {
    if (!activeCase?.id) {
      setFindingsData(null);
      setError(null);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const resp = await analysisService.getFindings(activeCase.id, {
        severity: severityFilter || undefined,
        ruleId: ruleFilter || undefined,
        search: searchTerm || undefined,
        limit: 100,
      });
      setFindingsData(resp);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [activeCase?.id, severityFilter, ruleFilter, searchTerm]);

  useEffect(() => {
    loadCases();
  }, [loadCases]);

  useEffect(() => {
    loadFindings();
  }, [loadFindings]);

  const handleSelectFinding = async (row) => {
    setDetailLoading(true);
    setSourceRecords(null);
    try {
      const detail = await analysisService.getFindingById(
        activeCase.id,
        row.finding_id
      );
      setSelectedFinding(detail);
    } catch (err) {
      notify({
        type: "error",
        title: "Finding Lookup Failed",
        message: err.message,
      });
    } finally {
      setDetailLoading(false);
    }
  };

  const handleInspectRecord = async (ref) => {
    if (!selectedFinding) return;
    setRecordsLoading(true);
    setHighlightedRecordId(ref.record_id);
    try {
      const data = await analysisService.getEvidenceRecords(ref.evidence_id, {
        analysisRunId: selectedFinding.analysis_run_id,
      });
      setSourceRecords({
        filename: ref.original_filename,
        targetLocator: ref.record_locator,
        records: data.items || [],
      });
    } catch (err) {
      notify({
        type: "error",
        title: "Record Lookup Failed",
        message: err.message,
      });
    } finally {
      setRecordsLoading(false);
    }
  };

  const columns = [
    {
      key: "severity",
      label: "Severity",
      render: (row) => (
        <StatusBadge value={row.severity.toLowerCase()} label={row.severity} />
      ),
    },
    {
      key: "rule_id",
      label: "Rule",
      render: (row) => (
        <div>
          <span className="font-mono text-xs font-semibold text-teal-300">
            {row.rule_id}
          </span>
          <p className="text-xs text-slate-300">{row.rule_name}</p>
        </div>
      ),
    },
    {
      key: "title",
      label: "Finding & Observation",
      render: (row) => (
        <div>
          <p className="font-medium text-slate-100">{row.title}</p>
          <p className="mt-0.5 max-w-md text-xs text-slate-400">
            {row.observation}
          </p>
        </div>
      ),
    },
    {
      key: "supporting_filenames",
      label: "Supporting Files",
      render: (row) => (
        <div className="flex flex-wrap gap-1">
          {(row.supporting_filenames || []).map((fn) => (
            <span
              key={fn}
              className="rounded border border-forensic-border bg-forensic-surface px-1.5 py-0.5 font-mono text-[10px] text-slate-300"
            >
              {fn}
            </span>
          ))}
        </div>
      ),
    },
    {
      key: "risk_score",
      label: "Rule Points",
      render: (row) => (
        <span className="font-mono text-xs font-semibold text-amber-300">
          +{row.risk_score}
        </span>
      ),
    },
    {
      key: "review_status",
      label: "Review",
      render: (row) => <StatusBadge value={row.review_status} />,
    },
  ];

  const referenceColumns = [
    {
      key: "original_filename",
      label: "Source File",
      render: (r) => (
        <span className="font-mono text-xs font-semibold text-slate-100">
          {r.original_filename}
        </span>
      ),
    },
    {
      key: "record_locator",
      label: "Locator",
      render: (r) => (
        <span className="rounded border border-teal-500/30 bg-teal-500/10 px-2 py-0.5 font-mono text-[11px] text-teal-300">
          {r.record_locator}
        </span>
      ),
    },
    {
      key: "original_timestamp",
      label: "Original Timestamp",
      render: (r) => (
        <span className="font-mono text-[11px] text-slate-400">
          {r.original_timestamp || "No timestamp"}
        </span>
      ),
    },
    {
      key: "context",
      label: "Evidence Context",
      render: (r) => (
        <p className="max-w-md break-all font-mono text-[11px] text-slate-300">
          {r.context}
        </p>
      ),
    },
    {
      key: "action",
      label: "Inspect",
      render: (r) => (
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            handleInspectRecord(r);
          }}
          className="inline-flex items-center gap-1.5 rounded-md border border-forensic-border bg-forensic-elevated px-2.5 py-1 text-xs font-medium text-slate-200 hover:border-teal-500/40 hover:text-white"
        >
          <FileCode2 className="h-3.5 w-3.5 text-teal-400" />
          Source Record
        </button>
      ),
    },
  ];

  const riskSummary = findingsData?.risk_score_summary;
  const sevCounts = findingsData?.severity_counts || { HIGH: 0, MEDIUM: 0, LOW: 0 };

  return (
    <div>
      <PageHeader
        title="Suspicious Findings"
        subtitle="Explainable rule-based detections (R001-R005) with transparent 0-100 triage prioritization."
        breadcrumbs={[
          { label: "Dashboard", to: "/" },
          { label: "Suspicious Findings" },
        ]}
        actions={
          activeCase && (
            <button
              type="button"
              onClick={loadFindings}
              className="inline-flex items-center gap-2 rounded-lg border border-forensic-border bg-forensic-card px-3.5 py-2 text-xs font-medium text-slate-200 hover:bg-forensic-elevated"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh Findings
            </button>
          )
        }
      />

      <div className="mb-6 rounded-xl border border-forensic-border bg-forensic-card p-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Target Investigation Case
            </p>
            {activeCase ? (
              <p className="mt-1 text-sm text-slate-100">
                <span className="font-mono font-semibold text-teal-300">
                  {activeCase.case_number}
                </span>{" "}
                — {activeCase.title}
              </p>
            ) : (
              <p className="mt-1 text-xs text-amber-300">
                Select an investigation case to review detection findings.
              </p>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <select
              aria-label="Select active case for findings"
              value={activeCase?.id || ""}
              disabled={casesLoading}
              onChange={(e) => {
                const chosen = cases.find((c) => c.id === e.target.value);
                setActiveCase(chosen || null);
                setSelectedFinding(null);
                setSourceRecords(null);
              }}
              className="rounded-lg border border-forensic-border bg-forensic-bg px-3 py-2 text-xs text-slate-100 focus:border-teal-500 focus:outline-none"
            >
              <option value="">-- Select Case --</option>
              {cases.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.case_number} — {c.title}
                </option>
              ))}
            </select>

            <Link
              to="/timeline"
              className="rounded-lg border border-forensic-border bg-forensic-elevated px-3 py-2 text-xs font-medium text-slate-200 hover:text-white"
            >
              Event Timeline →
            </Link>
          </div>
        </div>
      </div>

      {activeCase && findingsData && (
        <>
          <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              title="Prioritization Score"
              value={`${riskSummary?.total_score ?? 0} / 100`}
              subtitle="Deduplicated rule triage score"
              icon={Gauge}
              accent="teal"
            />
            <StatCard
              title="High Severity"
              value={sevCounts.HIGH ?? 0}
              subtitle="Immediate analyst triage"
              icon={ShieldAlert}
              accent="amber"
            />
            <StatCard
              title="Medium Severity"
              value={sevCounts.MEDIUM ?? 0}
              subtitle="Review behavioral anomalies"
              icon={AlertTriangle}
              accent="blue"
            />
            <StatCard
              title="Low / Correlation"
              value={sevCounts.LOW ?? 0}
              subtitle="Cross-source review links"
              icon={AlertTriangle}
              accent="teal"
            />
          </div>

          {riskSummary && (
            <div className="mb-6 rounded-xl border border-forensic-border bg-forensic-card p-4">
              <div className="flex flex-col justify-between gap-2 border-b border-forensic-border pb-3 sm:flex-row sm:items-center">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-200">
                  Risk Score Breakdown (Anti-Double-Counting)
                </h2>
                <span className="font-mono text-xs text-teal-300">
                  Total: {riskSummary.total_score} / 100
                </span>
              </div>
              <p className="mt-2 text-xs text-slate-400">
                {riskSummary.scoring_methodology}
              </p>
              {riskSummary.contributions.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {riskSummary.contributions.map((c) => (
                    <div
                      key={c.rule_id}
                      className="inline-flex items-center gap-2 rounded-lg border border-forensic-border bg-forensic-surface px-3 py-1.5 text-xs"
                    >
                      <span className="font-mono font-semibold text-teal-300">
                        {c.rule_id}
                      </span>
                      <span className="text-slate-200">{c.rule_name}</span>
                      <StatusBadge value={c.severity.toLowerCase()} label={c.severity} />
                      <span className="font-mono font-semibold text-amber-300">
                        +{c.points}
                      </span>
                      <span className="text-[11px] text-slate-400">
                        ({c.finding_count} finding{c.finding_count === 1 ? "" : "s"})
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          <div className="mb-4 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex flex-wrap items-center gap-1.5">
              {SEVERITY_FILTERS.map((f) => (
                <button
                  key={f.label}
                  type="button"
                  onClick={() => setSeverityFilter(f.value)}
                  className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${
                    severityFilter === f.value
                      ? "border-teal-500/40 bg-teal-500/15 text-teal-300"
                      : "border-forensic-border bg-forensic-card text-slate-300 hover:bg-forensic-elevated"
                  }`}
                >
                  {f.label}
                </button>
              ))}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Filter by rule"
                value={ruleFilter}
                onChange={(e) => setRuleFilter(e.target.value)}
                className="rounded-lg border border-forensic-border bg-forensic-card px-2.5 py-1.5 text-xs text-slate-100 focus:border-teal-500 focus:outline-none"
              >
                <option value="">All Rules</option>
                {(findingsData.rules_catalog || []).map((r) => (
                  <option key={r.rule_id} value={r.rule_id}>
                    {r.rule_id} — {r.rule_name}
                  </option>
                ))}
              </select>

              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-500" />
                <input
                  type="text"
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  placeholder="Search findings..."
                  className="rounded-lg border border-forensic-border bg-forensic-card py-1.5 pl-8 pr-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-teal-500 focus:outline-none"
                />
              </div>
            </div>
          </div>

          {loading && <LoadingState message="Loading suspicious-pattern findings..." />}
          {!loading && error && <ErrorState message={error} onRetry={loadFindings} />}
          {!loading && !error && (
            <DataTable
              columns={columns}
              rows={findingsData.items}
              keyField="finding_id"
              onRowClick={handleSelectFinding}
              emptyState={
                <EmptyState
                  icon={AlertTriangle}
                  title="No suspicious findings triggered"
                  description="No detection rules (R001-R005) matched the current case evidence and filters."
                />
              }
            />
          )}
        </>
      )}

      {detailLoading && (
        <div className="mt-6">
          <LoadingState message="Loading finding provenance..." />
        </div>
      )}

      {!detailLoading && selectedFinding && (
        <div className="mt-6 space-y-5 rounded-xl border border-teal-500/30 bg-forensic-card p-5">
          <div className="flex items-start justify-between gap-3 border-b border-forensic-border pb-4">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge
                  value={selectedFinding.severity.toLowerCase()}
                  label={selectedFinding.severity}
                />
                <span className="font-mono text-xs font-semibold text-teal-300">
                  {selectedFinding.rule_id}
                </span>
                <span className="text-sm font-semibold text-slate-100">
                  {selectedFinding.title}
                </span>
              </div>
              <p className="mt-1 text-xs text-slate-400">
                {selectedFinding.description}
              </p>
            </div>
            <button
              type="button"
              onClick={() => {
                setSelectedFinding(null);
                setSourceRecords(null);
              }}
              aria-label="Close finding details"
              className="rounded-md p-1 text-slate-400 hover:bg-forensic-elevated hover:text-slate-200"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-4 text-xs">
              <p className="font-semibold uppercase tracking-wider text-teal-300">
                Observation (Evidence Facts)
              </p>
              <p className="mt-1.5 leading-relaxed text-slate-200">
                {selectedFinding.observation}
              </p>
            </div>
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-4 text-xs">
              <p className="font-semibold uppercase tracking-wider text-amber-300">
                Interpretation (Analyst Guidance)
              </p>
              <p className="mt-1.5 leading-relaxed text-slate-200">
                {selectedFinding.interpretation}
              </p>
            </div>
          </div>

          {selectedFinding.rule && (
            <div className="rounded-lg border border-forensic-border bg-forensic-bg p-3.5 text-xs text-slate-300">
              <span className="font-semibold text-slate-100">Rule Logic: </span>
              {selectedFinding.rule.implementation_logic}{" "}
              <span className="font-mono text-[11px] text-slate-400">
                Params: {JSON.stringify(selectedFinding.rule.configurable_parameters)}
              </span>
            </div>
          )}

          <div>
            <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-300">
              Supporting Original Evidence References ({selectedFinding.supporting_record_references.length})
            </h3>
            <DataTable
              columns={referenceColumns}
              rows={selectedFinding.supporting_record_references}
              keyField="record_id"
            />
          </div>
        </div>
      )}

      {recordsLoading && (
        <div className="mt-6">
          <LoadingState message="Loading source Unified Evidence Records..." />
        </div>
      )}

      {!recordsLoading && sourceRecords && (
        <div className="mt-6 rounded-xl border border-blue-500/30 bg-forensic-card p-5">
          <div className="mb-3 flex items-center justify-between border-b border-forensic-border pb-3">
            <div>
              <h3 className="text-sm font-semibold text-slate-100">
                Source Record Inspection — {sourceRecords.filename}
              </h3>
              <p className="mt-0.5 font-mono text-xs text-blue-300">
                Target locator: {sourceRecords.targetLocator}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setSourceRecords(null)}
              aria-label="Close source record viewer"
              className="rounded-md p-1 text-slate-400 hover:bg-forensic-elevated hover:text-slate-200"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          <div className="max-h-96 space-y-2 overflow-y-auto pr-1">
            {sourceRecords.records.map((rec) => {
              const isMatch = rec.record_id === highlightedRecordId;
              return (
                <div
                  key={rec.record_id}
                  className={`rounded-lg border p-3 text-xs ${
                    isMatch
                      ? "border-teal-400 bg-teal-500/10"
                      : "border-forensic-border bg-forensic-surface"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-semibold text-teal-300">
                      {rec.record_locator}
                    </span>
                    <span className="font-mono text-[11px] text-slate-400">
                      {rec.observed_timestamp
                        ? formatUtcTimestamp(rec.observed_timestamp)
                        : "No timestamp"}
                    </span>
                  </div>
                  <p className="mt-1 break-all font-mono text-slate-200">{rec.content}</p>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
