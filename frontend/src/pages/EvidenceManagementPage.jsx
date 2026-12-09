import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Copy,
  Eye,
  HardDriveUpload,
  Play,
  RefreshCw,
  ShieldCheck,
  X,
  XCircle,
} from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { DataTable } from "../components/DataTable";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { FileUploadArea } from "../components/FileUploadArea";
import { LoadingState } from "../components/LoadingState";
import { PageHeader } from "../components/PageHeader";
import { StatusBadge } from "../components/StatusBadge";
import { useCaseContext } from "../hooks/useCaseContext";
import { useNotifications } from "../hooks/useNotifications";
import { analysisService } from "../services/analysisService";
import { caseService } from "../services/caseService";
import { evidenceService } from "../services/evidenceService";
import { formatBytes, formatUtcTimestamp } from "../utils/formatters";

const FILE_TYPE_FILTERS = [
  { value: "", label: "All Formats" },
  { value: "txt", label: "TXT" },
  { value: "log", label: "LOG" },
  { value: "csv", label: "CSV" },
  { value: "json", label: "JSON" },
];

export function EvidenceManagementPage() {
  const navigate = useNavigate();
  const { activeCase, setActiveCase } = useCaseContext();
  const { notify } = useNotifications();
  const [analyzing, setAnalyzing] = useState(false);

  const [cases, setCases] = useState([]);
  const [casesLoading, setCasesLoading] = useState(true);

  const [stagedFiles, setStagedFiles] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(null);
  const [batchResults, setBatchResults] = useState(null);

  const [evidenceItems, setEvidenceItems] = useState([]);
  const [inventoryLoading, setInventoryLoading] = useState(false);
  const [inventoryError, setInventoryError] = useState(null);
  const [fileTypeFilter, setFileTypeFilter] = useState("");

  const [selectedEvidence, setSelectedEvidence] = useState(null);
  const [integrityReport, setIntegrityReport] = useState(null);
  const [checkingIntegrity, setCheckingIntegrity] = useState(false);

  const loadCases = useCallback(async () => {
    setCasesLoading(true);
    try {
      const response = await caseService.listCases();
      setCases(response.items || []);
    } catch {
      // Case selector remains graceful; activeCase context may still hold a case.
    } finally {
      setCasesLoading(false);
    }
  }, []);

  const loadEvidence = useCallback(async () => {
    if (!activeCase?.id) {
      setEvidenceItems([]);
      setInventoryError(null);
      return;
    }
    setInventoryLoading(true);
    setInventoryError(null);
    try {
      const response = await evidenceService.listCaseEvidence(activeCase.id, {
        fileType: fileTypeFilter || undefined,
      });
      setEvidenceItems(response.items || []);
    } catch (err) {
      setInventoryError(err.message);
    } finally {
      setInventoryLoading(false);
    }
  }, [activeCase?.id, fileTypeFilter]);

  useEffect(() => {
    loadCases();
  }, [loadCases]);

  useEffect(() => {
    loadEvidence();
  }, [loadEvidence]);

  const handleAddFiles = (incoming) => {
    setStagedFiles((prev) => [...prev, ...incoming]);
  };

  const handleRemoveFile = (index) => {
    setStagedFiles((prev) => prev.filter((_, idx) => idx !== index));
  };

  const handleUpload = async () => {
    if (!activeCase?.id || stagedFiles.length === 0) return;
    setUploading(true);
    setUploadProgress(0);
    setBatchResults(null);
    try {
      const result = await evidenceService.uploadEvidence(
        activeCase.id,
        stagedFiles,
        setUploadProgress
      );
      setBatchResults(result);

      if (result.uploaded_count > 0 && result.failed_count === 0) {
        notify({
          type: "success",
          title: "Evidence Ingested",
          message: `${result.uploaded_count} file(s) stored and SHA-256 verified.`,
        });
        setStagedFiles([]);
      } else if (result.uploaded_count > 0 && result.failed_count > 0) {
        notify({
          type: "info",
          title: "Partial Evidence Upload",
          message: `${result.uploaded_count} uploaded, ${result.failed_count} failed validation.`,
        });
        setStagedFiles([]);
      } else {
        notify({
          type: "error",
          title: "Upload Rejected",
          message: `All ${result.failed_count} file(s) failed validation.`,
        });
      }

      await loadEvidence();
    } catch (err) {
      notify({
        type: "error",
        title: "Upload Error",
        message: err.message,
      });
    } finally {
      setUploading(false);
      setUploadProgress(null);
    }
  };

  const handleInspectEvidence = async (row) => {
    setSelectedEvidence(row);
    setIntegrityReport(null);
    try {
      const fresh = await evidenceService.getEvidenceById(row.id);
      setSelectedEvidence(fresh);
    } catch (err) {
      notify({
        type: "error",
        title: "Metadata Lookup Failed",
        message: err.message,
      });
    }
  };

  const handleVerifyIntegrity = async (row) => {
    setSelectedEvidence(row);
    setCheckingIntegrity(true);
    setIntegrityReport(null);
    try {
      const report = await evidenceService.verifyIntegrity(row.id);
      setIntegrityReport(report);
      notify({
        type: report.integrity_status === "verified" ? "success" : "error",
        title:
          report.integrity_status === "verified"
            ? "Integrity Verified"
            : "Integrity Alert",
        message:
          report.integrity_status === "verified"
            ? `${row.original_filename} SHA-256 matches recorded digest.`
            : `${row.original_filename} integrity status: ${report.integrity_status}.`,
      });
    } catch (err) {
      notify({
        type: "error",
        title: "Integrity Check Failed",
        message: err.message,
      });
    } finally {
      setCheckingIntegrity(false);
    }
  };

  const copyHash = async (hashValue) => {
    try {
      await navigator.clipboard.writeText(hashValue);
      notify({
        type: "info",
        title: "SHA-256 Copied",
        message: "Full 64-character SHA-256 digest copied to clipboard.",
      });
    } catch {
      notify({
        type: "error",
        title: "Copy Unavailable",
        message: "Clipboard access was blocked by the browser.",
      });
    }
  };

  const handleAnalyzeAll = async () => {
    if (!activeCase?.id || analyzing) return;
    setAnalyzing(true);
    try {
      const run = await analysisService.runCaseAnalysis(activeCase.id);
      notify({
        type: run.failed_files > 0 ? "info" : "success",
        title: "Evidence Parsed",
        message: `${run.processed_files} file(s) parsed, ${run.entities_extracted} unique entities extracted.`,
      });
      await loadEvidence();
      navigate("/entities");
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

  const columns = [
    {
      key: "original_filename",
      label: "Original Filename",
      render: (row) => (
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium text-forensic-ink">{row.original_filename}</span>
          {row.is_duplicate_hash && (
            <StatusBadge value="duplicate" label="Duplicate Hash" />
          )}
        </div>
      ),
    },
    {
      key: "file_type",
      label: "Format",
      render: (row) => (
        <span className="rounded border border-forensic-border bg-forensic-bg px-2 py-0.5 font-mono text-xs uppercase text-forensic-teal">
          {row.file_type}
        </span>
      ),
    },
    {
      key: "file_size",
      label: "Size",
      render: (row) => (
        <span className="font-mono text-xs text-forensic-secondary">
          {formatBytes(row.file_size)}
        </span>
      ),
    },
    {
      key: "sha256_hash",
      label: "SHA-256 Digest",
      render: (row) => (
        <div className="flex items-center gap-1.5">
          <code className="font-mono text-xs text-forensic-secondary" title={row.sha256_hash}>
            {row.sha256_hash.slice(0, 16)}…{row.sha256_hash.slice(-8)}
          </code>
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              copyHash(row.sha256_hash);
            }}
            title="Copy full SHA-256"
            aria-label={`Copy SHA-256 for ${row.original_filename}`}
            className="rounded p-1 text-forensic-muted hover:bg-forensic-elevated hover:text-forensic-teal"
          >
            <Copy className="h-3.5 w-3.5" />
          </button>
        </div>
      ),
    },
    {
      key: "processing_status",
      label: "Status",
      render: (row) => <StatusBadge value={row.processing_status} />,
    },
    {
      key: "uploaded_at",
      label: "Uploaded (UTC)",
      render: (row) => (
        <span className="font-mono text-xs text-forensic-muted">
          {formatUtcTimestamp(row.uploaded_at)}
        </span>
      ),
    },
    {
      key: "actions",
      label: "Actions",
      render: (row) => (
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              handleInspectEvidence(row);
            }}
            className="inline-flex items-center gap-1 rounded-md border border-forensic-border bg-forensic-elevated px-2.5 py-1 text-xs font-medium text-forensic-ink hover:border-forensic-accent/40 hover:text-forensic-accent"
          >
            <Eye className="h-3.5 w-3.5" />
            Metadata
          </button>
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              handleVerifyIntegrity(row);
            }}
            className="inline-flex items-center gap-1 rounded-md border border-forensic-teal/35 bg-forensic-teal/10 px-2.5 py-1 text-xs font-medium text-forensic-teal hover:bg-forensic-teal/20"
          >
            <ShieldCheck className="h-3.5 w-3.5" />
            Verify
          </button>
        </div>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Evidence Management"
        subtitle="Multi-file forensic artifact ingestion, controlled storage, and SHA-256 integrity verification."
        breadcrumbs={[
          { label: "Dashboard", to: "/" },
          { label: "Evidence Management" },
        ]}
        actions={
          activeCase && (
            <div className="flex flex-wrap items-center gap-2.5">
              <button
                type="button"
                onClick={loadEvidence}
                className="inline-flex items-center gap-2 rounded-lg border border-forensic-border bg-forensic-card px-3.5 py-2 text-xs font-medium text-forensic-ink hover:bg-forensic-elevated"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh Inventory
              </button>
              <button
                type="button"
                disabled={analyzing || evidenceItems.length === 0}
                onClick={handleAnalyzeAll}
                className="inline-flex items-center gap-2 rounded-lg bg-forensic-accent px-4 py-2 text-xs font-semibold text-forensic-bg transition-colors hover:bg-status-high disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Play className="h-3.5 w-3.5" />
                {analyzing ? "Analyzing..." : "Analyze Evidence"}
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
                Select an existing case or create one to ingest evidence files.
              </p>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <select
              aria-label="Select active case"
              value={activeCase?.id || ""}
              disabled={casesLoading}
              onChange={(e) => {
                const chosen = cases.find((item) => item.id === e.target.value);
                setActiveCase(chosen || null);
                setBatchResults(null);
                setSelectedEvidence(null);
                setIntegrityReport(null);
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
              to="/investigations/new"
              className="rounded-lg border border-forensic-border bg-forensic-elevated px-3 py-2 text-xs font-medium text-forensic-ink hover:border-forensic-accent/40"
            >
              + New Case
            </Link>
          </div>
        </div>
      </div>

      <FileUploadArea
        disabled={!activeCase}
        selectedFiles={stagedFiles}
        onAddFiles={handleAddFiles}
        onRemoveFile={handleRemoveFile}
        onClearFiles={() => setStagedFiles([])}
        onUpload={handleUpload}
        uploading={uploading}
        uploadProgress={uploadProgress}
      />

      {batchResults && (
        <div className="mt-6 rounded-xl border border-forensic-border bg-forensic-card p-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-display text-sm font-semibold text-forensic-ink">
              Latest Upload Batch Results
            </h2>
            <div className="flex items-center gap-2 text-xs">
              <StatusBadge
                value="uploaded"
                label={`${batchResults.uploaded_count} Uploaded`}
              />
              {batchResults.failed_count > 0 && (
                <StatusBadge
                  value="failed"
                  label={`${batchResults.failed_count} Failed`}
                />
              )}
            </div>
          </div>

          <ul className="space-y-2">
            {batchResults.results.map((item, idx) => (
              <li
                key={`${item.filename}-${idx}`}
                className={`flex flex-col justify-between gap-2 rounded-lg border px-3.5 py-2.5 text-xs sm:flex-row sm:items-center ${
                  item.status === "uploaded"
                    ? "border-status-success/35 bg-status-success/10"
                    : "border-status-critical/35 bg-status-critical/10"
                }`}
              >
                <div className="flex items-start gap-2.5">
                  {item.status === "uploaded" ? (
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-status-success" />
                  ) : (
                    <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-status-critical" />
                  )}
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-medium text-forensic-ink">{item.filename}</span>
                      {item.duplicate_detected && (
                        <StatusBadge value="duplicate" label="Duplicate SHA-256" />
                      )}
                      {item.error_code && (
                        <span className="font-mono text-[11px] text-status-critical">
                          [{item.error_code}]
                        </span>
                      )}
                    </div>
                    <p className="mt-0.5 text-forensic-secondary">{item.message}</p>
                    {item.evidence?.sha256_hash && (
                      <p className="mt-1 font-mono text-[11px] text-forensic-muted">
                        SHA-256: {item.evidence.sha256_hash}
                      </p>
                    )}
                  </div>
                </div>
                <StatusBadge value={item.status} />
              </li>
            ))}
          </ul>
        </div>
      )}

      {selectedEvidence && (
        <div className="mt-6 rounded-xl border border-forensic-accent/35 bg-forensic-card p-5">
          <div className="mb-4 flex items-start justify-between gap-3 border-b border-forensic-border pb-3">
            <div>
              <h2 className="font-display text-sm font-semibold text-forensic-ink">
                Evidence Provenance &amp; Integrity Inspector
              </h2>
              <p className="mt-0.5 font-mono text-xs text-forensic-teal">
                {selectedEvidence.original_filename}
              </p>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={checkingIntegrity}
                onClick={() => handleVerifyIntegrity(selectedEvidence)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-forensic-accent px-3 py-1.5 text-xs font-semibold text-forensic-bg hover:bg-status-high disabled:opacity-60"
              >
                <ShieldCheck className="h-3.5 w-3.5" />
                {checkingIntegrity ? "Recalculating..." : "Recheck Integrity"}
              </button>
              <button
                type="button"
                onClick={() => {
                  setSelectedEvidence(null);
                  setIntegrityReport(null);
                }}
                aria-label="Close evidence inspector"
                className="rounded-md p-1 text-forensic-muted hover:bg-forensic-elevated hover:text-forensic-ink"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>

          <dl className="grid gap-3 text-xs sm:grid-cols-2 lg:grid-cols-3">
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3">
              <dt className="text-forensic-muted">Evidence ID</dt>
              <dd className="mt-1 break-all font-mono text-forensic-ink">{selectedEvidence.id}</dd>
            </div>
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3">
              <dt className="text-forensic-muted">Case ID</dt>
              <dd className="mt-1 break-all font-mono text-forensic-ink">{selectedEvidence.case_id}</dd>
            </div>
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3">
              <dt className="text-forensic-muted">Internal Storage Path</dt>
              <dd className="mt-1 break-all font-mono text-forensic-ink">
                {selectedEvidence.storage_path}
              </dd>
            </div>
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3">
              <dt className="text-forensic-muted">File Type &amp; Size</dt>
              <dd className="mt-1 font-mono text-forensic-ink">
                {selectedEvidence.file_type.toUpperCase()} • {formatBytes(selectedEvidence.file_size)} ({selectedEvidence.file_size} bytes)
              </dd>
            </div>
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3">
              <dt className="text-forensic-muted">Uploaded (UTC)</dt>
              <dd className="mt-1 font-mono text-forensic-ink">
                {formatUtcTimestamp(selectedEvidence.uploaded_at)}
              </dd>
            </div>
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3">
              <dt className="text-forensic-muted">Processing Status</dt>
              <dd className="mt-1">
                <StatusBadge value={selectedEvidence.processing_status} />
              </dd>
            </div>
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3 sm:col-span-2 lg:col-span-3">
              <div className="flex items-center justify-between">
                <dt className="text-forensic-muted">Recorded SHA-256 Digest</dt>
                <button
                  type="button"
                  onClick={() => copyHash(selectedEvidence.sha256_hash)}
                  className="inline-flex items-center gap-1 text-[11px] text-forensic-accent hover:text-status-high"
                >
                  <Copy className="h-3 w-3" />
                  Copy
                </button>
              </div>
              <dd className="mt-1 break-all font-mono text-forensic-teal">
                {selectedEvidence.sha256_hash}
              </dd>
            </div>
          </dl>

          {selectedEvidence.is_duplicate_hash && (
            <div className="mt-3 flex items-start gap-2.5 rounded-lg border border-status-medium/35 bg-status-medium/10 p-3 text-xs text-status-medium">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              <div>
                <p className="font-semibold">Duplicate SHA-256 Detected Within Case</p>
                <p className="mt-0.5 opacity-85">
                  Matching evidence record IDs:{" "}
                  <span className="font-mono">
                    {selectedEvidence.duplicate_of_ids?.join(", ") || "Multiple records"}
                  </span>
                </p>
              </div>
            </div>
          )}

          {integrityReport && (
            <div
              className={`mt-4 rounded-lg border p-4 text-xs ${
                integrityReport.integrity_status === "verified"
                  ? "border-status-success/40 bg-status-success/10"
                  : "border-status-critical/40 bg-status-critical/10"
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-forensic-ink">
                  Live Disk Integrity Verification
                </span>
                <StatusBadge value={integrityReport.integrity_status} />
              </div>
              <div className="mt-2 space-y-1 font-mono text-[11px] text-forensic-secondary">
                <p>Recorded SHA-256: {integrityReport.recorded_sha256}</p>
                <p>Computed SHA-256: {integrityReport.computed_sha256 || "N/A (file missing)"}</p>
                <p>
                  Size Check: {integrityReport.actual_size ?? "—"} / {integrityReport.recorded_size} bytes • Checked {formatUtcTimestamp(integrityReport.checked_at)}
                </p>
              </div>
            </div>
          )}
        </div>
      )}

      {activeCase && (
        <section className="mt-8">
          <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <h2 className="font-display text-sm font-semibold uppercase tracking-wider text-forensic-ink">
              Case Evidence Inventory ({evidenceItems.length})
            </h2>
            <div className="flex flex-wrap items-center gap-1.5">
              {FILE_TYPE_FILTERS.map((filter) => (
                <button
                  key={filter.label}
                  type="button"
                  onClick={() => setFileTypeFilter(filter.value)}
                  className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${
                    fileTypeFilter === filter.value
                      ? "border-forensic-accent/40 bg-forensic-accent/15 text-forensic-accent"
                      : "border-forensic-border bg-forensic-card text-forensic-secondary hover:bg-forensic-elevated"
                  }`}
                >
                  {filter.label}
                </button>
              ))}
            </div>
          </div>

          {inventoryLoading && <LoadingState message="Loading evidence inventory..." />}
          {!inventoryLoading && inventoryError && (
            <ErrorState message={inventoryError} onRetry={loadEvidence} />
          )}
          {!inventoryLoading && !inventoryError && (
            <DataTable
              columns={columns}
              rows={evidenceItems}
              onRowClick={handleInspectEvidence}
              emptyState={
                <EmptyState
                  icon={HardDriveUpload}
                  title="No evidence files uploaded for this case"
                  description="Drop TXT, LOG, CSV, or JSON artifacts above to store them with SHA-256 integrity tracking."
                />
              }
            />
          )}
        </section>
      )}
    </div>
  );
}
