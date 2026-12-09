import { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  Cpu,
  FileCode2,
  Loader2,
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
import { StatusBadge } from "../components/StatusBadge";
import { useCaseContext } from "../hooks/useCaseContext";
import { useNotifications } from "../hooks/useNotifications";
import { analysisService } from "../services/analysisService";
import { caseService } from "../services/caseService";
import { formatUtcTimestamp } from "../utils/formatters";

const ENTITY_TYPE_FILTERS = [
  { value: "", label: "All Types" },
  { value: "EMAIL", label: "EMAIL" },
  { value: "IP", label: "IP" },
  { value: "URL", label: "URL" },
  { value: "PHONE", label: "PHONE" },
  { value: "TRANSACTION_ID", label: "TRANSACTION_ID" },
];

const PIPELINE_STAGES = [
  "Load Stored Evidence",
  "Parser Registry",
  "Unified Evidence Records",
  "Entity Extraction & Validation",
  "Normalized Entity Storage",
];

export function EntityExplorerPage() {
  const { activeCase, setActiveCase } = useCaseContext();
  const { notify } = useNotifications();

  const [cases, setCases] = useState([]);
  const [casesLoading, setCasesLoading] = useState(true);

  const [analyzing, setAnalyzing] = useState(false);
  const [stageIndex, setStageIndex] = useState(-1);
  const [latestRun, setLatestRun] = useState(null);

  const [entities, setEntities] = useState([]);
  const [entitiesLoading, setEntitiesLoading] = useState(false);
  const [entitiesError, setEntitiesError] = useState(null);

  const [entityTypeFilter, setEntityTypeFilter] = useState("");
  const [searchTerm, setSearchTerm] = useState("");

  const [selectedEntity, setSelectedEntity] = useState(null);
  const [sourceRecords, setSourceRecords] = useState(null);
  const [recordsLoading, setRecordsLoading] = useState(false);
  const [highlightedRecordId, setHighlightedRecordId] = useState(null);

  const loadCases = useCallback(async () => {
    setCasesLoading(true);
    try {
      const resp = await caseService.listCases();
      setCases(resp.items || []);
    } catch {
      // Keep graceful if case dropdown fails while activeCase exists.
    } finally {
      setCasesLoading(false);
    }
  }, []);

  const loadRunsAndEntities = useCallback(async () => {
    if (!activeCase?.id) {
      setLatestRun(null);
      setEntities([]);
      setEntitiesError(null);
      return;
    }
    setEntitiesLoading(true);
    setEntitiesError(null);
    try {
      const [runsResp, entitiesResp] = await Promise.all([
        analysisService.listCaseAnalysisRuns(activeCase.id),
        analysisService.getEntities(activeCase.id, {
          entityType: entityTypeFilter || undefined,
          search: searchTerm || undefined,
        }),
      ]);
      const runs = runsResp.items || [];
      setLatestRun(runs.length > 0 ? runs[0] : null);
      setEntities(entitiesResp.items || []);
    } catch (err) {
      setEntitiesError(err.message);
    } finally {
      setEntitiesLoading(false);
    }
  }, [activeCase?.id, entityTypeFilter, searchTerm]);

  useEffect(() => {
    loadCases();
  }, [loadCases]);

  useEffect(() => {
    loadRunsAndEntities();
  }, [loadRunsAndEntities]);

  const handleAnalyzeEvidence = async () => {
    if (!activeCase?.id || analyzing) return;
    setAnalyzing(true);
    setStageIndex(0);
    setSelectedEntity(null);
    setSourceRecords(null);

    const timer = setInterval(() => {
      setStageIndex((prev) =>
        prev < PIPELINE_STAGES.length - 1 ? prev + 1 : prev
      );
    }, 350);

    try {
      const run = await analysisService.runCaseAnalysis(activeCase.id);
      clearInterval(timer);
      setStageIndex(PIPELINE_STAGES.length - 1);
      setLatestRun(run);
      notify({
        type: run.failed_files > 0 ? "info" : "success",
        title: "Analysis Run Finished",
        message: `Processed ${run.processed_files} file(s), ${run.records_created} record(s), ${run.entities_extracted} unique entities.`,
      });
      await loadRunsAndEntities();
    } catch (err) {
      clearInterval(timer);
      setStageIndex(-1);
      notify({
        type: "error",
        title: "Analysis Failed",
        message: err.message,
      });
    } finally {
      setAnalyzing(false);
    }
  };

  const handleOpenSourceRecord = async (occ) => {
    setRecordsLoading(true);
    setHighlightedRecordId(occ.record_id);
    try {
      const data = await analysisService.getEvidenceRecords(occ.evidence_id, {
        analysisRunId: occ.analysis_run_id,
      });
      setSourceRecords({
        evidenceId: occ.evidence_id,
        filename: occ.original_filename,
        targetLocator: occ.record_locator,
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

  const columns = [
    {
      key: "entity_type",
      label: "Type",
      render: (row) => (
        <StatusBadge value={row.entity_type.toLowerCase()} label={row.entity_type} />
      ),
    },
    {
      key: "normalized_value",
      label: "Normalized Value",
      render: (row) => (
        <span className="break-all font-mono text-xs font-semibold text-teal-300">
          {row.normalized_value}
        </span>
      ),
    },
    {
      key: "original_value",
      label: "Observed Original",
      render: (row) => (
        <span className="break-all font-mono text-xs text-slate-300">
          {row.original_value}
        </span>
      ),
    },
    {
      key: "occurrence_count",
      label: "Occurrences",
      render: (row) => (
        <span className="inline-flex items-center rounded-md border border-forensic-border bg-forensic-bg px-2 py-0.5 font-mono text-xs text-slate-100">
          {row.occurrence_count}
        </span>
      ),
    },
    {
      key: "source_filenames",
      label: "Source Files",
      render: (row) => (
        <div className="flex flex-wrap gap-1">
          {(row.source_filenames || []).map((name) => (
            <span
              key={name}
              className="rounded border border-forensic-border bg-forensic-surface px-1.5 py-0.5 font-mono text-[11px] text-slate-300"
            >
              {name}
            </span>
          ))}
        </div>
      ),
    },
    {
      key: "last_seen_at",
      label: "Last Seen (UTC)",
      render: (row) => (
        <span className="font-mono text-xs text-slate-400">
          {formatUtcTimestamp(row.last_seen_at)}
        </span>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Entity Explorer"
        subtitle="Run unified parsing across uploaded artifacts and inspect validated entities with source provenance."
        breadcrumbs={[
          { label: "Dashboard", to: "/" },
          { label: "Entity Explorer" },
        ]}
        actions={
          activeCase && (
            <div className="flex flex-wrap items-center gap-2.5">
              <button
                type="button"
                onClick={loadRunsAndEntities}
                className="inline-flex items-center gap-2 rounded-lg border border-forensic-border bg-forensic-card px-3.5 py-2 text-xs font-medium text-slate-200 hover:bg-forensic-elevated"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh
              </button>
              <button
                type="button"
                disabled={analyzing}
                onClick={handleAnalyzeEvidence}
                className="inline-flex items-center gap-2 rounded-lg bg-teal-500 px-4 py-2 text-xs font-semibold text-slate-950 transition-colors hover:bg-teal-400 disabled:opacity-60"
              >
                {analyzing ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Play className="h-3.5 w-3.5" />
                )}
                {analyzing ? "Analyzing Evidence..." : "Analyze Evidence"}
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
                Select an investigation case to parse evidence and browse extracted entities.
              </p>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <select
              aria-label="Select active case for entity explorer"
              value={activeCase?.id || ""}
              disabled={casesLoading}
              onChange={(e) => {
                const chosen = cases.find((c) => c.id === e.target.value);
                setActiveCase(chosen || null);
                setSelectedEntity(null);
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
              to="/evidence"
              className="rounded-lg border border-forensic-border bg-forensic-elevated px-3 py-2 text-xs font-medium text-slate-200 hover:text-white"
            >
              Manage Evidence →
            </Link>
          </div>
        </div>
      </div>

      {analyzing && (
        <div className="mb-6 rounded-xl border border-teal-500/30 bg-forensic-card p-5">
          <div className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-teal-300">
            <Cpu className="h-4 w-4 animate-pulse" />
            Analysis Pipeline Running
          </div>
          <div className="grid gap-2 sm:grid-cols-5">
            {PIPELINE_STAGES.map((label, idx) => {
              const active = idx <= stageIndex;
              return (
                <div
                  key={label}
                  className={`rounded-lg border px-3 py-2 text-xs ${
                    active
                      ? "border-teal-500/40 bg-teal-500/10 text-teal-200"
                      : "border-forensic-border bg-forensic-surface text-slate-500"
                  }`}
                >
                  <span className="font-mono text-[10px]">0{idx + 1}</span>
                  <p className="mt-0.5 font-medium">{label}</p>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {latestRun && (
        <div className="mb-6 rounded-xl border border-forensic-border bg-forensic-card p-5">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-forensic-border pb-3">
            <div className="flex items-center gap-2.5">
              <CheckCircle2 className="h-4 w-4 text-teal-400" />
              <h2 className="text-sm font-semibold text-slate-100">
                Latest Analysis Run Summary
              </h2>
              <StatusBadge value={latestRun.status} />
            </div>
            <span className="font-mono text-xs text-slate-400">
              Run ID: {latestRun.id.slice(0, 8)} • {formatUtcTimestamp(latestRun.completed_at || latestRun.started_at)}
            </span>
          </div>

          <div className="mt-4 grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3">
              <p className="text-[11px] text-slate-400">Processed Files</p>
              <p className="mt-1 font-mono text-lg font-semibold text-emerald-300">
                {latestRun.processed_files}
              </p>
            </div>
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3">
              <p className="text-[11px] text-slate-400">Skipped Files</p>
              <p className="mt-1 font-mono text-lg font-semibold text-slate-300">
                {latestRun.skipped_files}
              </p>
            </div>
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3">
              <p className="text-[11px] text-slate-400">Failed Files</p>
              <p className="mt-1 font-mono text-lg font-semibold text-rose-300">
                {latestRun.failed_files}
              </p>
            </div>
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3">
              <p className="text-[11px] text-slate-400">Unified Records</p>
              <p className="mt-1 font-mono text-lg font-semibold text-slate-100">
                {latestRun.records_created}
              </p>
            </div>
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3">
              <p className="text-[11px] text-slate-400">Unique Entities</p>
              <p className="mt-1 font-mono text-lg font-semibold text-teal-300">
                {latestRun.entities_extracted}
              </p>
            </div>
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3">
              <p className="text-[11px] text-slate-400">Occurrences</p>
              <p className="mt-1 font-mono text-lg font-semibold text-blue-300">
                {latestRun.occurrences_created}
              </p>
            </div>
          </div>

          {latestRun.file_results && latestRun.file_results.length > 0 && (
            <div className="mt-4 flex flex-wrap gap-2">
              {latestRun.file_results.map((fr) => (
                <div
                  key={fr.evidence_id}
                  className="inline-flex items-center gap-2 rounded-lg border border-forensic-border bg-forensic-bg px-3 py-1.5 text-xs"
                >
                  <span className="font-mono text-slate-200">{fr.original_filename}</span>
                  <StatusBadge value={fr.status} />
                  {fr.status === "processed" && (
                    <span className="font-mono text-[11px] text-slate-400">
                      {fr.records_created} rec / {fr.occurrences_created} occ
                    </span>
                  )}
                  {fr.error_message && (
                    <span className="text-[11px] text-rose-300">{fr.error_message}</span>
                  )}
                </div>
              ))}
            </div>
          )}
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

            <div className="relative w-full lg:max-w-xs">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
              <input
                type="text"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder="Search entity, filename, or context..."
                className="w-full rounded-lg border border-forensic-border bg-forensic-card py-2 pl-9 pr-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-teal-500 focus:outline-none"
              />
            </div>
          </div>

          {entitiesLoading && <LoadingState message="Loading extracted entities..." />}
          {!entitiesLoading && entitiesError && (
            <ErrorState message={entitiesError} onRetry={loadRunsAndEntities} />
          )}
          {!entitiesLoading && !entitiesError && (
            <DataTable
              columns={columns}
              rows={entities}
              onRowClick={(row) => {
                setSelectedEntity(row);
                setSourceRecords(null);
              }}
              emptyState={
                <EmptyState
                  icon={Search}
                  title="No extracted entities found"
                  description="Upload evidence files in Evidence Management and click Analyze Evidence to populate extracted entities."
                  action={
                    <button
                      type="button"
                      disabled={analyzing}
                      onClick={handleAnalyzeEvidence}
                      className="inline-flex items-center gap-2 rounded-lg bg-teal-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-teal-400"
                    >
                      <Play className="h-3.5 w-3.5" />
                      Analyze Evidence Now
                    </button>
                  }
                />
              }
            />
          )}
        </>
      )}

      {selectedEntity && (
        <div className="mt-6 rounded-xl border border-teal-500/30 bg-forensic-card p-5">
          <div className="mb-4 flex items-start justify-between gap-3 border-b border-forensic-border pb-3">
            <div>
              <div className="flex items-center gap-2">
                <StatusBadge
                  value={selectedEntity.entity_type.toLowerCase()}
                  label={selectedEntity.entity_type}
                />
                <span className="font-mono text-sm font-semibold text-teal-300">
                  {selectedEntity.normalized_value}
                </span>
              </div>
              <p className="mt-1 text-xs text-slate-400">
                {selectedEntity.occurrence_count} occurrence(s) across{" "}
                {selectedEntity.source_filenames?.join(", ")}
              </p>
            </div>
            <button
              type="button"
              onClick={() => {
                setSelectedEntity(null);
                setSourceRecords(null);
              }}
              aria-label="Close entity occurrences"
              className="rounded-md p-1 text-slate-400 hover:bg-forensic-elevated hover:text-slate-200"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="space-y-2.5">
            {selectedEntity.occurrences.map((occ) => (
              <div
                key={occ.id}
                className="flex flex-col justify-between gap-3 rounded-lg border border-forensic-border bg-forensic-surface p-3.5 text-xs sm:flex-row sm:items-center"
              >
                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono font-semibold text-slate-100">
                      {occ.original_filename}
                    </span>
                    <span className="rounded border border-teal-500/30 bg-teal-500/10 px-1.5 py-0.5 font-mono text-[11px] text-teal-300">
                      {occ.record_locator}
                    </span>
                    <span className="font-mono text-[11px] text-slate-400">
                      Original: {occ.original_value}
                    </span>
                  </div>
                  <p className="break-all font-mono text-[11px] text-slate-300">
                    {occ.context}
                  </p>
                  <p className="text-[11px] text-slate-500">
                    Method: {occ.extraction_method} • Observed:{" "}
                    {occ.observed_timestamp
                      ? formatUtcTimestamp(occ.observed_timestamp)
                      : "No timestamp in source"}
                  </p>
                </div>

                <button
                  type="button"
                  onClick={() => handleOpenSourceRecord(occ)}
                  className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-forensic-border bg-forensic-elevated px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-teal-500/40 hover:text-white"
                >
                  <FileCode2 className="h-3.5 w-3.5 text-teal-400" />
                  View Source Record
                </button>
              </div>
            ))}
          </div>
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
                Source Unified Evidence Records — {sourceRecords.filename}
              </h3>
              <p className="mt-0.5 font-mono text-xs text-blue-300">
                Navigated to locator: {sourceRecords.targetLocator}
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
                      <span className="rounded border border-forensic-border bg-forensic-bg px-1.5 py-0.5 font-mono text-[10px] uppercase text-slate-400">
                        {rec.parser_type}
                      </span>
                      {isMatch && (
                        <StatusBadge value="active" label="Matched Source" />
                      )}
                    </div>
                    <span className="font-mono text-[11px] text-slate-400">
                      {rec.observed_timestamp
                        ? formatUtcTimestamp(rec.observed_timestamp)
                        : "No timestamp"}
                    </span>
                  </div>
                  <p className="mt-1.5 break-all font-mono text-slate-200">
                    {rec.content}
                  </p>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
