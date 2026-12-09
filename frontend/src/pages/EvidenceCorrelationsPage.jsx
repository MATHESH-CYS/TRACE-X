import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ArrowUpDown,
  FileCode2,
  FileText,
  GitBranch,
  Layers,
  Link2,
  Play,
  RefreshCw,
  Search,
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

const ENTITY_TYPE_FILTERS = [
  { value: "", label: "All Types" },
  { value: "EMAIL", label: "EMAIL" },
  { value: "PHONE", label: "PHONE" },
  { value: "IP", label: "IP" },
  { value: "URL", label: "URL" },
  { value: "TRANSACTION_ID", label: "TRANSACTION_ID" },
];

export function EvidenceCorrelationsPage() {
  const { activeCase, setActiveCase } = useCaseContext();
  const { notify } = useNotifications();

  const [cases, setCases] = useState([]);
  const [casesLoading, setCasesLoading] = useState(true);

  const [summary, setSummary] = useState(null);
  const [correlations, setCorrelations] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [analyzing, setAnalyzing] = useState(false);

  const [entityTypeFilter, setEntityTypeFilter] = useState("");
  const [sourceFileFilter, setSourceFileFilter] = useState("");
  const [searchTerm, setSearchTerm] = useState("");
  const [sortBy, setSortBy] = useState("source_file_count");
  const [sortOrder, setSortOrder] = useState("desc");

  const [selectedCorrelation, setSelectedCorrelation] = useState(null);
  const [relatedInfo, setRelatedInfo] = useState(null);
  const [relatedLoading, setRelatedLoading] = useState(false);

  const [sourceRecords, setSourceRecords] = useState(null);
  const [recordsLoading, setRecordsLoading] = useState(false);
  const [highlightedRecordId, setHighlightedRecordId] = useState(null);

  const loadCases = useCallback(async () => {
    setCasesLoading(true);
    try {
      const resp = await caseService.listCases();
      setCases(resp.items || []);
    } catch {
      // Keep graceful if dropdown fails while activeCase exists.
    } finally {
      setCasesLoading(false);
    }
  }, []);

  const loadCorrelations = useCallback(async () => {
    if (!activeCase?.id) {
      setSummary(null);
      setCorrelations([]);
      setError(null);
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const [summaryResp, listResp] = await Promise.all([
        analysisService.getCorrelationSummary(activeCase.id, {
          entityType: entityTypeFilter || undefined,
          sourceFile: sourceFileFilter || undefined,
        }),
        analysisService.getCorrelations(activeCase.id, {
          entityType: entityTypeFilter || undefined,
          sourceFile: sourceFileFilter || undefined,
          search: searchTerm || undefined,
          sortBy,
          sortOrder,
        }),
      ]);
      setSummary(summaryResp);
      setCorrelations(listResp.items || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [
    activeCase?.id,
    entityTypeFilter,
    sourceFileFilter,
    searchTerm,
    sortBy,
    sortOrder,
  ]);

  useEffect(() => {
    loadCases();
  }, [loadCases]);

  useEffect(() => {
    loadCorrelations();
  }, [loadCorrelations]);

  const availableFiles = useMemo(() => {
    const fileSet = new Set();
    correlations.forEach((c) => {
      (c.supporting_filenames || []).forEach((fn) => fileSet.add(fn));
    });
    return Array.from(fileSet).sort();
  }, [correlations]);

  const handleRunAnalysis = async () => {
    if (!activeCase?.id || analyzing) return;
    setAnalyzing(true);
    setSelectedCorrelation(null);
    setRelatedInfo(null);
    setSourceRecords(null);
    try {
      const run = await analysisService.runCaseAnalysis(activeCase.id);
      notify({
        type: "success",
        title: "Correlation Pipeline Complete",
        message: `Analyzed ${run.processed_files} file(s). Refreshing cross-source correlations.`,
      });
      await loadCorrelations();
    } catch (err) {
      notify({
        type: "error",
        title: "Analysis Failed",
        message: err.message,
      });
    } finally {
      setAnalyzing(false);
    }
  };

  const handleSelectCorrelation = async (row) => {
    setSelectedCorrelation(row);
    setSourceRecords(null);
    setRelatedLoading(true);
    try {
      const related = await analysisService.getRelatedEntities(
        activeCase.id,
        row.source_entity_id,
        { analysisRunId: row.analysis_run_id }
      );
      setRelatedInfo(related);
    } catch (err) {
      notify({
        type: "error",
        title: "Related Entities Lookup Failed",
        message: err.message,
      });
    } finally {
      setRelatedLoading(false);
    }
  };

  const handleOpenSourceRecord = async (ref) => {
    if (!selectedCorrelation) return;
    setRecordsLoading(true);
    setHighlightedRecordId(ref.record_id);
    try {
      const data = await analysisService.getEvidenceRecords(ref.evidence_id, {
        analysisRunId: selectedCorrelation.analysis_run_id,
      });
      setSourceRecords({
        filename: ref.original_filename,
        targetLocator: ref.record_locator,
        records: data.items || [],
      });
    } catch (err) {
      notify({
        type: "error",
        title: "Source Record Lookup Failed",
        message: err.message,
      });
    } finally {
      setRecordsLoading(false);
    }
  };

  const correlationColumns = [
    {
      key: "entity_type",
      label: "Entity Type",
      render: (row) => (
        <StatusBadge value={row.entity_type.toLowerCase()} label={row.entity_type} />
      ),
    },
    {
      key: "normalized_value",
      label: "Correlated Identifier",
      render: (row) => (
        <div>
          <p className="break-all font-mono text-xs font-semibold text-teal-300">
            {row.normalized_value}
          </p>
          {row.original_values?.length > 1 && (
            <p className="mt-0.5 font-mono text-[11px] text-slate-400">
              Variants: {row.original_values.join(", ")}
            </p>
          )}
        </div>
      ),
    },
    {
      key: "source_file_count",
      label: "Source Files",
      render: (row) => (
        <div className="space-y-1">
          <span className="inline-flex items-center rounded-md border border-teal-500/30 bg-teal-500/10 px-2 py-0.5 font-mono text-xs font-semibold text-teal-300">
            {row.source_file_count} files
          </span>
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
        </div>
      ),
    },
    {
      key: "occurrence_count",
      label: "Occurrences",
      render: (row) => (
        <span className="font-mono text-xs text-slate-200">{row.occurrence_count}</span>
      ),
    },
    {
      key: "explanation",
      label: "Explainable Link",
      render: (row) => (
        <p className="max-w-md text-xs leading-relaxed text-slate-300">
          {row.explanation}
        </p>
      ),
    },
  ];

  const supportingRefColumns = [
    {
      key: "original_filename",
      label: "Source File",
      render: (ref) => (
        <span className="font-mono text-xs font-semibold text-slate-100">
          {ref.original_filename}
        </span>
      ),
    },
    {
      key: "record_locator",
      label: "Record Locator",
      render: (ref) => (
        <span className="rounded border border-teal-500/30 bg-teal-500/10 px-2 py-0.5 font-mono text-[11px] text-teal-300">
          {ref.record_locator}
        </span>
      ),
    },
    {
      key: "original_value",
      label: "Original Value",
      render: (ref) => (
        <span className="break-all font-mono text-xs text-slate-200">
          {ref.original_value}
        </span>
      ),
    },
    {
      key: "context",
      label: "Evidence Context",
      render: (ref) => (
        <p className="max-w-md break-all font-mono text-[11px] text-slate-300">
          {ref.context}
        </p>
      ),
    },
    {
      key: "observed_timestamp",
      label: "Observed (UTC)",
      render: (ref) => (
        <span className="font-mono text-[11px] text-slate-400">
          {ref.observed_timestamp ? formatUtcTimestamp(ref.observed_timestamp) : "No timestamp"}
        </span>
      ),
    },
    {
      key: "action",
      label: "Source",
      render: (ref) => (
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            handleOpenSourceRecord(ref);
          }}
          className="inline-flex items-center gap-1.5 rounded-md border border-forensic-border bg-forensic-elevated px-2.5 py-1 text-xs font-medium text-slate-200 hover:border-teal-500/40 hover:text-white"
        >
          <FileCode2 className="h-3.5 w-3.5 text-teal-400" />
          Inspect Record
        </button>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Evidence Correlations"
        subtitle="Explainable cross-source exact normalized matches linking entities across multiple evidence files."
        breadcrumbs={[
          { label: "Dashboard", to: "/" },
          { label: "Evidence Correlations" },
        ]}
        actions={
          activeCase && (
            <div className="flex flex-wrap items-center gap-2.5">
              <button
                type="button"
                onClick={loadCorrelations}
                className="inline-flex items-center gap-2 rounded-lg border border-forensic-border bg-forensic-card px-3.5 py-2 text-xs font-medium text-slate-200 hover:bg-forensic-elevated"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh
              </button>
              <button
                type="button"
                disabled={analyzing}
                onClick={handleRunAnalysis}
                className="inline-flex items-center gap-2 rounded-lg bg-teal-500 px-4 py-2 text-xs font-semibold text-slate-950 transition-colors hover:bg-teal-400 disabled:opacity-60"
              >
                <Play className="h-3.5 w-3.5" />
                {analyzing ? "Correlating..." : "Re-run Analysis"}
              </button>
            </div>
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
                Select an investigation case to inspect cross-source correlations.
              </p>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <select
              aria-label="Select active case for correlations"
              value={activeCase?.id || ""}
              disabled={casesLoading}
              onChange={(e) => {
                const chosen = cases.find((c) => c.id === e.target.value);
                setActiveCase(chosen || null);
                setSelectedCorrelation(null);
                setRelatedInfo(null);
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
              to="/entities"
              className="rounded-lg border border-forensic-border bg-forensic-elevated px-3 py-2 text-xs font-medium text-slate-200 hover:text-white"
            >
              Entity Explorer →
            </Link>
          </div>
        </div>
      </div>

      {activeCase && summary && (
        <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard
            title="Correlated Entities"
            value={summary.total_correlated_entities}
            subtitle="Appearing in ≥ 2 evidence files"
            icon={GitBranch}
            accent="teal"
          />
          <StatCard
            title="Source Files Linked"
            value={summary.distinct_source_files_involved}
            subtitle="Distinct evidence files correlated"
            icon={FileText}
            accent="blue"
          />
          <StatCard
            title="Supporting Occurrences"
            value={summary.total_supporting_occurrences}
            subtitle="Traceable evidence records"
            icon={Layers}
            accent="blue"
          />
          <StatCard
            title="Graph Entity Links"
            value={summary.total_entity_evidence_links}
            subtitle="Entity-to-evidence provenance edges"
            icon={Link2}
            accent="teal"
          />
        </div>
      )}

      {activeCase && (
        <>
          <div className="mb-4 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex flex-wrap items-center gap-1.5">
              {ENTITY_TYPE_FILTERS.map((f) => (
                <button
                  key={f.label}
                  type="button"
                  onClick={() => setEntityTypeFilter(f.value)}
                  className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${
                    entityTypeFilter === f.value
                      ? "border-teal-500/40 bg-teal-500/15 text-teal-300"
                      : "border-forensic-border bg-forensic-card text-slate-300 hover:bg-forensic-elevated"
                  }`}
                >
                  {f.label}
                </button>
              ))}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-500" />
                <input
                  type="text"
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  placeholder="Search value or explanation..."
                  className="rounded-lg border border-forensic-border bg-forensic-card py-1.5 pl-8 pr-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-teal-500 focus:outline-none"
                />
              </div>

              <select
                aria-label="Filter by source file"
                value={sourceFileFilter}
                onChange={(e) => setSourceFileFilter(e.target.value)}
                className="rounded-lg border border-forensic-border bg-forensic-card px-2.5 py-1.5 text-xs text-slate-100 focus:border-teal-500 focus:outline-none"
              >
                <option value="">All Source Files</option>
                {availableFiles.map((fn) => (
                  <option key={fn} value={fn}>
                    {fn}
                  </option>
                ))}
              </select>

              <select
                aria-label="Sort correlations"
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value)}
                className="rounded-lg border border-forensic-border bg-forensic-card px-2.5 py-1.5 text-xs text-slate-100 focus:border-teal-500 focus:outline-none"
              >
                <option value="source_file_count">Sort: Source Files</option>
                <option value="occurrence_count">Sort: Occurrences</option>
                <option value="entity_type">Sort: Entity Type</option>
                <option value="normalized_value">Sort: Value</option>
              </select>

              <button
                type="button"
                onClick={() =>
                  setSortOrder((prev) => (prev === "desc" ? "asc" : "desc"))
                }
                title="Toggle sort direction"
                className="inline-flex items-center gap-1 rounded-lg border border-forensic-border bg-forensic-card px-2.5 py-1.5 text-xs text-slate-200 hover:bg-forensic-elevated"
              >
                <ArrowUpDown className="h-3.5 w-3.5 text-teal-400" />
                {sortOrder.toUpperCase()}
              </button>
            </div>
          </div>

          {loading && <LoadingState message="Loading cross-source correlations..." />}
          {!loading && error && <ErrorState message={error} onRetry={loadCorrelations} />}
          {!loading && !error && (
            <DataTable
              columns={correlationColumns}
              rows={correlations}
              keyField="relationship_id"
              onRowClick={handleSelectCorrelation}
              emptyState={
                <EmptyState
                  icon={GitBranch}
                  title="No cross-source correlations detected"
                  description="Correlations appear when an extracted EMAIL, PHONE, IP, URL, or TRANSACTION_ID occurs in two or more distinct evidence files within this case."
                  action={
                    <Link
                      to="/evidence"
                      className="inline-flex items-center gap-2 rounded-lg bg-teal-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-teal-400"
                    >
                      Upload & Analyze Evidence
                    </Link>
                  }
                />
              }
            />
          )}
        </>
      )}

      {selectedCorrelation && (
        <div className="mt-6 space-y-5 rounded-xl border border-teal-500/30 bg-forensic-card p-5">
          <div className="flex items-start justify-between gap-3 border-b border-forensic-border pb-4">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge
                  value={selectedCorrelation.entity_type.toLowerCase()}
                  label={selectedCorrelation.entity_type}
                />
                <span className="font-mono text-sm font-semibold text-teal-300">
                  {selectedCorrelation.normalized_value}
                </span>
                <span className="rounded border border-forensic-border bg-forensic-bg px-2 py-0.5 font-mono text-[11px] text-slate-300">
                  Rule: {selectedCorrelation.rule_id}
                </span>
              </div>
              <p className="mt-2 text-sm text-slate-200">
                {selectedCorrelation.explanation}
              </p>
            </div>
            <button
              type="button"
              onClick={() => {
                setSelectedCorrelation(null);
                setRelatedInfo(null);
                setSourceRecords(null);
              }}
              aria-label="Close correlation details"
              className="rounded-md p-1 text-slate-400 hover:bg-forensic-elevated hover:text-slate-200"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div>
            <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-300">
              Supporting Evidence Records ({selectedCorrelation.source_record_references.length})
            </h3>
            <DataTable
              columns={supportingRefColumns}
              rows={selectedCorrelation.source_record_references}
              keyField="occurrence_id"
            />
          </div>

          {relatedLoading && (
            <LoadingState message="Loading co-occurring entities in shared files..." />
          )}

          {!relatedLoading && relatedInfo && relatedInfo.related_entities?.length > 0 && (
            <div>
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-300">
                Co-occurring Entities in Shared Files ({relatedInfo.related_entities.length})
              </h3>
              <p className="mb-3 text-[11px] text-slate-400">
                Informational co-occurrence only: entities appear in the same evidence file(s) without inferring identity equivalence.
              </p>
              <div className="grid gap-2.5 sm:grid-cols-2">
                {relatedInfo.related_entities.map((rel) => (
                  <div
                    key={rel.entity_id}
                    className="rounded-lg border border-forensic-border bg-forensic-surface p-3 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <StatusBadge
                          value={rel.entity_type.toLowerCase()}
                          label={rel.entity_type}
                        />
                        <span className="font-mono font-semibold text-slate-100">
                          {rel.normalized_value}
                        </span>
                      </div>
                      <span className="font-mono text-[11px] text-teal-300">
                        {rel.shared_filenames.length} shared file(s)
                      </span>
                    </div>
                    <p className="mt-1.5 text-[11px] text-slate-400">{rel.explanation}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {recordsLoading && (
        <div className="mt-6">
          <LoadingState message="Loading Unified Evidence Records..." />
        </div>
      )}

      {!recordsLoading && sourceRecords && (
        <div className="mt-6 rounded-xl border border-blue-500/30 bg-forensic-card p-5">
          <div className="mb-3 flex items-center justify-between border-b border-forensic-border pb-3">
            <div>
              <h3 className="text-sm font-semibold text-slate-100">
                Source Record Navigation — {sourceRecords.filename}
              </h3>
              <p className="mt-0.5 font-mono text-xs text-blue-300">
                Highlighted locator: {sourceRecords.targetLocator}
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
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-semibold text-teal-300">
                        {rec.record_locator}
                      </span>
                      {isMatch && <StatusBadge value="active" label="Supporting Record" />}
                    </div>
                    <span className="font-mono text-[11px] text-slate-400">
                      {rec.observed_timestamp
                        ? formatUtcTimestamp(rec.observed_timestamp)
                        : "No timestamp"}
                    </span>
                  </div>
                  <p className="mt-1.5 break-all font-mono text-slate-200">{rec.content}</p>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
