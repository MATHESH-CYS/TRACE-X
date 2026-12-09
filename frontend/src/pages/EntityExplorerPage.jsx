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
        <span className="break-all font-mono text-xs font-semibold text-forensic-teal">
          {row.normalized_value}
        </span>
      ),
    },
    {
      key: "original_value",
      label: "Observed Original",
      render: (row) => (
        <span className="break-all font-mono text-xs text-forensic-secondary">
          {row.original_value}
        </span>
      ),
    },
    {
      key: "occurrence_count",
      label: "Occurrences",
      render: (row) => (
        <span className="inline-flex items-center rounded-md border border-forensic-border bg-forensic-bg px-2 py-0.5 font-mono text-xs text-forensic-ink">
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
              className="rounded border border-forensic-border bg-forensic-surface px-1.5 py-0.5 font-mono text-[11px] text-forensic-secondary"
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
        <span className="font-mono text-xs text-forensic-muted">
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
                className="inline-flex items-center gap-2 rounded-lg border border-forensic-border bg-forensic-card px-3.5 py-2 text-xs font-medium text-forensic-ink hover:bg-forensic-elevated"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh
              </button>
              <button
                type="button"
                disabled={analyzing}
                onClick={handleAnalyzeEvidence}
                className="inline-flex items-center gap-2 rounded-lg bg-forensic-accent px-4 py-2 text-xs font-semibold text-forensic-bg transition-colors hover:bg-status-high disabled:opacity-60"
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
            <p className="text-xs font-semibold uppercase tracking-wider text-forensic-muted">
              Target Investigation Case
            </p>
            {activeCase ? (
              <p className="mt-1 text-sm text-forensic-ink">
                <span className="font-mono font-semibold text-forensic-teal">
                  {activeCase.case_number}
                </span>{" "}
                — {activeCase.title}
              </p>
            ) : (
              <p className="mt-1 text-xs text-status-medium">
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
              className="rounded-lg border border-forensic-border bg-forensic-bg px-3 py-2 text-xs text-forensic-ink focus:border-forensic-accent focus:outline-none"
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
              className="rounded-lg border border-forensic-border bg-forensic-elevated px-3 py-2 text-xs font-medium text-forensic-ink hover:border-forensic-accent/40"
            >
              Manage Evidence →
            </Link>
          </div>
        </div>
      </div>

      {analyzing && (
        <div className="mb-6 rounded-xl border border-forensic-accent/35 bg-forensic-card p-5">
          <div className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-forensic-accent">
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
                      ? "border-forensic-accent/40 bg-forensic-accent/10 text-forensic-accent"
                      : "border-forensic-border bg-forensic-surface text-forensic-muted"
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
              <CheckCircle2 className="h-4 w-4 text-forensic-teal" />
              <h2 className="font-display text-sm font-semibold text-forensic-ink">
                Latest Analysis Run Summary
              </h2>
              <StatusBadge value={latestRun.status} />
            </div>
            <span className="font-mono text-xs text-forensic-muted">
              Run ID: {latestRun.id.slice(0, 8)} • {formatUtcTimestamp(latestRun.completed_at || latestRun.started_at)}
            </span>
          </div>

          <div className="mt-4 grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3">
              <p className="text-[11px] text-forensic-muted">Processed Files</p>
              <p className="mt-1 font-mono text-lg font-semibold text-status-success">
                {latestRun.processed_files}
              </p>
            </div>
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3">
              <p className="text-[11px] text-forensic-muted">Skipped Files</p>
              <p className="mt-1 font-mono text-lg font-semibold text-forensic-secondary">
                {latestRun.skipped_files}
              </p>
            </div>
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3">
              <p className="text-[11px] text-forensic-muted">Failed Files</p>
              <p className="mt-1 font-mono text-lg font-semibold text-status-critical">
                {latestRun.failed_files}
              </p>
            </div>
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3">
              <p className="text-[11px] text-forensic-muted">Unified Records</p>
              <p className="mt-1 font-mono text-lg font-semibold text-forensic-ink">
                {latestRun.records_created}
              </p>
            </div>
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3">
              <p className="text-[11px] text-forensic-muted">Unique Entities</p>
              <p className="mt-1 font-mono text-lg font-semibold text-forensic-teal">
                {latestRun.entities_extracted}
              </p>
            </div>
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3">
              <p className="text-[11px] text-forensic-muted">Occurrences</p>
              <p className="mt-1 font-mono text-lg font-semibold text-forensic-blue">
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
                  <span className="font-mono text-forensic-ink">{fr.original_filename}</span>
                  <StatusBadge value={fr.status} />
                  {fr.status === "processed" && (
                    <span className="font-mono text-[11px] text-forensic-muted">
                      {fr.records_created} rec / {fr.occurrences_created} occ
                    </span>
                  )}
                  {fr.error_message && (
                    <span className="text-[11px] text-status-critical">{fr.error_message}</span>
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
                      ? "border-forensic-accent/40 bg-forensic-accent/15 text-forensic-accent"
                      : "border-forensic-border bg-forensic-card text-forensic-secondary hover:bg-forensic-elevated"
                  }`}
                >
                  {f.label}
                </button>
              ))}
            </div>

            <div className="relative w-full lg:max-w-xs">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-forensic-muted" />
              <input
                type="text"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder="Search entity, filename, or context..."
                className="w-full rounded-lg border border-forensic-border bg-forensic-card py-2 pl-9 pr-3 text-xs text-forensic-ink placeholder:text-forensic-muted focus:border-forensic-accent focus:outline-none"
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
                      className="inline-flex items-center gap-2 rounded-lg bg-forensic-accent px-4 py-2 text-xs font-semibold text-forensic-bg hover:bg-status-high"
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
        <div className="mt-6 rounded-xl border border-forensic-accent/35 bg-forensic-card p-5">
          <div className="mb-4 flex items-start justify-between gap-3 border-b border-forensic-border pb-3">
            <div>
              <div className="flex items-center gap-2">
                <StatusBadge
                  value={selectedEntity.entity_type.toLowerCase()}
                  label={selectedEntity.entity_type}
                />
                <span className="font-mono text-sm font-semibold text-forensic-teal">
                  {selectedEntity.normalized_value}
                </span>
              </div>
              <p className="mt-1 text-xs text-forensic-muted">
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
              className="rounded-md p-1 text-forensic-muted hover:bg-forensic-elevated hover:text-forensic-ink"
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
                    <span className="font-mono font-semibold text-forensic-ink">
                      {occ.original_filename}
                    </span>
                    <span className="rounded border border-forensic-teal/35 bg-forensic-teal/10 px-1.5 py-0.5 font-mono text-[11px] text-forensic-teal">
                      {occ.record_locator}
                    </span>
                    <span className="font-mono text-[11px] text-forensic-muted">
                      Original: {occ.original_value}
                    </span>
                  </div>
                  <p className="break-all font-mono text-[11px] text-forensic-secondary">
                    {occ.context}
                  </p>
                  <p className="text-[11px] text-forensic-muted">
                    Method: {occ.extraction_method} • Observed:{" "}
                    {occ.observed_timestamp
                      ? formatUtcTimestamp(occ.observed_timestamp)
                      : "No timestamp in source"}
                  </p>
                </div>

                <button
                  type="button"
                  onClick={() => handleOpenSourceRecord(occ)}
                  className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-forensic-border bg-forensic-elevated px-3 py-1.5 text-xs font-medium text-forensic-ink hover:border-forensic-accent/40 hover:text-forensic-accent"
                >
                  <FileCode2 className="h-3.5 w-3.5 text-forensic-teal" />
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
        <div className="mt-6 rounded-xl border border-forensic-blue/35 bg-forensic-card p-5">
          <div className="mb-3 flex items-center justify-between border-b border-forensic-border pb-3">
            <div>
              <h3 className="font-display text-sm font-semibold text-forensic-ink">
                Source Unified Evidence Records — {sourceRecords.filename}
              </h3>
              <p className="mt-0.5 font-mono text-xs text-forensic-blue">
                Navigated to locator: {sourceRecords.targetLocator}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setSourceRecords(null)}
              aria-label="Close source record viewer"
              className="rounded-md p-1 text-forensic-muted hover:bg-forensic-elevated hover:text-forensic-ink"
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
                      ? "border-forensic-teal bg-forensic-teal/10"
                      : "border-forensic-border bg-forensic-surface"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-semibold text-forensic-teal">
                        {rec.record_locator}
                      </span>
                      <span className="rounded border border-forensic-border bg-forensic-bg px-1.5 py-0.5 font-mono text-[10px] uppercase text-forensic-muted">
                        {rec.parser_type}
                      </span>
                      {isMatch && (
                        <StatusBadge value="active" label="Matched Source" />
                      )}
                    </div>
                    <span className="font-mono text-[11px] text-forensic-muted">
                      {rec.observed_timestamp
                        ? formatUtcTimestamp(rec.observed_timestamp)
                        : "No timestamp"}
                    </span>
                  </div>
                  <p className="mt-1.5 break-all font-mono text-forensic-ink">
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
