import { useCallback, useEffect, useMemo, useState } from "react";
import {
  CheckCircle2,
  Download,
  FileBarChart2,
  FileText,
  Loader2,
  RefreshCw,
} from "lucide-react";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { DataTable } from "../components/DataTable";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingState } from "../components/LoadingState";
import { PageHeader } from "../components/PageHeader";
import { StatusBadge } from "../components/StatusBadge";
import { useCaseContext } from "../hooks/useCaseContext";
import { useNotifications } from "../hooks/useNotifications";
import { caseService } from "../services/caseService";
import { reportService } from "../services/reportService";
import { formatBytes, formatUtcTimestamp } from "../utils/formatters";

function triggerBrowserDownload(blob, filename) {
  const url = window.URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.URL.revokeObjectURL(url);
}

export function ReportsPage() {
  const { activeCase, setActiveCase } = useCaseContext();
  const { notify } = useNotifications();

  const [cases, setCases] = useState([]);
  const [casesLoading, setCasesLoading] = useState(true);

  const [preview, setPreview] = useState(null);
  const [overview, setOverview] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const [analystNotes, setAnalystNotes] = useState("");
  const [generating, setGenerating] = useState(false);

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

  const loadReportData = useCallback(async () => {
    if (!activeCase?.id) {
      setPreview(null);
      setOverview(null);
      setError(null);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [prevResp, overResp] = await Promise.all([
        reportService.getReportPreview(activeCase.id),
        reportService.getReportOverview(activeCase.id),
      ]);
      setPreview(prevResp);
      setOverview(overResp);
      if (prevResp.analyst_notes && prevResp.analyst_notes !== "Not Available") {
        setAnalystNotes((prev) => prev || prevResp.analyst_notes);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [activeCase?.id]);

  useEffect(() => {
    loadCases();
  }, [loadCases]);

  useEffect(() => {
    loadReportData();
  }, [loadReportData]);

  const handleGeneratePdf = async () => {
    if (!activeCase?.id || generating) return;
    setGenerating(true);
    try {
      const { blob, filename } = await reportService.generateReportPdf(
        activeCase.id,
        {
          analyst_notes: analystNotes.trim() || null,
          analysis_run_id: preview?.analysis_run_id || null,
        }
      );
      triggerBrowserDownload(blob, filename);
      notify({
        type: "success",
        title: "PDF Report Generated",
        message: `${filename} downloaded and archived.`,
      });
      await loadReportData();
    } catch (err) {
      notify({
        type: "error",
        title: "Report Generation Failed",
        message: err.message,
      });
    } finally {
      setGenerating(false);
    }
  };

  const handleDownloadLatest = async () => {
    if (!activeCase?.id) return;
    try {
      const { blob, filename } = await reportService.downloadLatestReportPdf(
        activeCase.id
      );
      triggerBrowserDownload(blob, filename);
    } catch (err) {
      notify({
        type: "error",
        title: "Download Failed",
        message: err.message,
      });
    }
  };

  const chartData = useMemo(() => {
    if (!preview) return [];
    const counts = preview.graph_summary?.node_type_counts || {};
    return Object.entries(counts).map(([name, count]) => ({ name, count }));
  }, [preview]);

  const evidenceColumns = [
    {
      key: "original_filename",
      label: "Filename",
      render: (r) => <span className="font-mono text-xs text-forensic-ink">{r.original_filename}</span>,
    },
    {
      key: "file_type",
      label: "Format / Size",
      render: (r) => (
        <span className="font-mono text-xs text-forensic-secondary">
          {r.file_type.toUpperCase()} • {formatBytes(r.file_size)}
        </span>
      ),
    },
    {
      key: "sha256_hash",
      label: "SHA-256",
      render: (r) => (
        <code className="break-all font-mono text-[11px] text-forensic-teal">
          {r.sha256_hash}
        </code>
      ),
    },
    {
      key: "uploaded_at",
      label: "Uploaded (UTC)",
      render: (r) => (
        <span className="font-mono text-[11px] text-forensic-muted">
          {formatUtcTimestamp(r.uploaded_at)}
        </span>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Forensic Reports"
        subtitle="Preview traceable case evidence, correlations, timeline, findings, and generate ReportLab PDF exports."
        breadcrumbs={[
          { label: "Dashboard", to: "/" },
          { label: "Reports" },
        ]}
        actions={
          activeCase && (
            <div className="flex flex-wrap items-center gap-2.5">
              <button
                type="button"
                onClick={loadReportData}
                className="inline-flex items-center gap-2 rounded-lg border border-forensic-border bg-forensic-card px-3.5 py-2 text-xs font-medium text-forensic-ink hover:bg-forensic-elevated"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh Preview
              </button>
              {overview?.has_generated_report && (
                <button
                  type="button"
                  onClick={handleDownloadLatest}
                  className="inline-flex items-center gap-2 rounded-lg border border-forensic-teal/40 bg-forensic-teal/10 px-3.5 py-2 text-xs font-medium text-forensic-teal hover:bg-forensic-teal/20"
                >
                  <Download className="h-3.5 w-3.5" />
                  Download Latest PDF
                </button>
              )}
              <button
                type="button"
                disabled={generating || !preview}
                onClick={handleGeneratePdf}
                className="inline-flex items-center gap-2 rounded-lg bg-forensic-accent px-4 py-2 text-xs font-semibold text-forensic-bg transition-colors hover:bg-status-high disabled:opacity-60"
              >
                {generating ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <FileBarChart2 className="h-3.5 w-3.5" />
                )}
                {generating ? "Generating PDF..." : "Generate & Download PDF"}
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
                Select an investigation case to preview and export a traceable PDF report.
              </p>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <select
              aria-label="Select active case for report"
              value={activeCase?.id || ""}
              disabled={casesLoading}
              onChange={(e) => {
                const chosen = cases.find((c) => c.id === e.target.value);
                setActiveCase(chosen || null);
                setAnalystNotes("");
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
              to="/graph"
              className="rounded-lg border border-forensic-border bg-forensic-elevated px-3 py-2 text-xs font-medium text-forensic-ink hover:border-forensic-accent/40"
            >
              Relationship Graph →
            </Link>
          </div>
        </div>
      </div>

      {!activeCase && (
        <EmptyState
          icon={FileBarChart2}
          title="No investigation selected"
          description="Choose a case above or from Investigations to assemble a live report preview and generate a downloadable PDF."
        />
      )}

      {activeCase && loading && <LoadingState message="Assembling forensic report preview..." />}
      {activeCase && !loading && error && <ErrorState message={error} onRetry={loadReportData} />}

      {activeCase && !loading && !error && preview && (
        <div className="space-y-6">
          <div className="grid gap-5 lg:grid-cols-3">
            <div className="rounded-xl border border-forensic-border bg-forensic-card p-5 lg:col-span-2">
              <label
                htmlFor="analyst-notes"
                className="mb-2 block text-xs font-semibold uppercase tracking-wider text-forensic-secondary"
              >
                Analyst Review Notes (Included in PDF Section 9)
              </label>
              <textarea
                id="analyst-notes"
                rows={4}
                value={analystNotes}
                onChange={(e) => setAnalystNotes(e.target.value)}
                placeholder="Enter analyst review notes, triage conclusions, or follow-up actions. Leave blank to display 'Not Available'."
                className="w-full rounded-lg border border-forensic-border bg-forensic-bg p-3 text-xs text-forensic-ink placeholder:text-forensic-muted focus:border-forensic-accent focus:outline-none"
              />
            </div>

            <div className="rounded-xl border border-forensic-border bg-forensic-card p-5 text-xs">
              <h2 className="font-display font-semibold uppercase tracking-wider text-forensic-secondary">
                Report Generation Status
              </h2>
              {overview?.has_generated_report && overview.latest_report ? (
                <div className="mt-3 space-y-2">
                  <div className="flex items-center gap-2 text-status-success">
                    <CheckCircle2 className="h-4 w-4" />
                    <span className="font-semibold">Latest PDF Archived</span>
                  </div>
                  <p className="font-mono text-forensic-ink">
                    {overview.latest_report.filename}
                  </p>
                  <p className="font-mono text-[11px] text-forensic-muted">
                    {formatBytes(overview.latest_report.file_size)} •{" "}
                    {formatUtcTimestamp(overview.latest_report.generated_at)}
                  </p>
                  <p className="break-all font-mono text-[10px] text-forensic-muted">
                    SHA-256: {overview.latest_report.sha256_hash}
                  </p>
                </div>
              ) : (
                <p className="mt-3 text-forensic-muted">
                  No PDF generated yet for this case. Click &quot;Generate &amp; Download PDF&quot; above to export and archive.
                </p>
              )}
            </div>
          </div>

          <div className="space-y-6 rounded-xl border border-forensic-border bg-forensic-card p-6">
            <div className="border-b border-forensic-border pb-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="font-display text-lg font-semibold text-forensic-ink">
                  {preview.report_title}
                </h2>
                <span className="rounded border border-forensic-teal/35 bg-forensic-teal/10 px-2.5 py-0.5 font-mono text-xs text-forensic-teal">
                  v{preview.report_version}
                </span>
              </div>
              <p className="mt-1 font-mono text-xs text-forensic-muted">
                Case: {preview.case.case_number} ({preview.case.id}) • Investigator:{" "}
                {preview.investigator_display} • Run ID:{" "}
                {preview.analysis_run_id || "Not Available"}
              </p>
            </div>

            <div>
              <div className="mb-3 flex items-center justify-between">
                <h3 className="font-display text-xs font-semibold uppercase tracking-wider text-forensic-teal">
                  1. Evidence Inventory (Direct Evidence Observations)
                </h3>
                <Link
                  to="/evidence"
                  className="text-xs text-forensic-accent hover:text-status-high"
                >
                  Open Evidence Management →
                </Link>
              </div>
              {preview.evidence_inventory.length > 0 ? (
                <DataTable columns={evidenceColumns} rows={preview.evidence_inventory} />
              ) : (
                <p className="text-xs text-forensic-muted">
                  Not Available — No evidence files uploaded.
                </p>
              )}
            </div>

            {chartData.length > 0 && (
              <div>
                <h3 className="mb-3 font-display text-xs font-semibold uppercase tracking-wider text-forensic-teal">
                  2. Graph &amp; Entity Distribution Summary
                </h3>
                <div className="h-56 rounded-lg border border-forensic-border bg-forensic-surface p-3">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData}>
                      <XAxis dataKey="name" stroke="#A2A2B3" fontSize={11} />
                      <YAxis stroke="#A2A2B3" fontSize={11} allowDecimals={false} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#282835",
                          borderColor: "#343443",
                          color: "#F4F4F7",
                          fontSize: "12px",
                        }}
                      />
                      <Bar dataKey="count" fill="#F59E42" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            )}

            <div>
              <div className="mb-3 flex items-center justify-between">
                <h3 className="font-display text-xs font-semibold uppercase tracking-wider text-forensic-teal">
                  3. Cross-Source Correlations (Computed Correlations: {preview.correlations.length})
                </h3>
                <Link
                  to="/correlations"
                  className="text-xs text-forensic-accent hover:text-status-high"
                >
                  Inspect Correlations →
                </Link>
              </div>
              {preview.correlations.length > 0 ? (
                <div className="space-y-2">
                  {preview.correlations.map((c) => (
                    <div
                      key={c.relationship_id}
                      className="rounded-lg border border-forensic-border bg-forensic-surface p-3 text-xs"
                    >
                      <div className="flex flex-wrap items-center gap-2">
                        <StatusBadge value={c.entity_type.toLowerCase()} label={c.entity_type} />
                        <span className="font-mono font-semibold text-forensic-teal">
                          {c.normalized_value}
                        </span>
                      </div>
                      <p className="mt-1 text-forensic-secondary">{c.explanation}</p>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-forensic-muted">
                  Not Available — No cross-source correlations detected.
                </p>
              )}
            </div>

            <div>
              <div className="mb-3 flex items-center justify-between">
                <h3 className="font-display text-xs font-semibold uppercase tracking-wider text-forensic-accent">
                  4. Suspicious Findings (Rule-Based Findings • Score {preview.risk_score_summary.total_score}/100)
                </h3>
                <Link
                  to="/findings"
                  className="text-xs text-forensic-accent hover:text-status-high"
                >
                  Open Findings Triage →
                </Link>
              </div>
              {preview.findings.length > 0 ? (
                <div className="space-y-2.5">
                  {preview.findings.map((f) => (
                    <div
                      key={f.finding_id}
                      className="rounded-lg border border-forensic-border bg-forensic-surface p-3.5 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <StatusBadge value={f.severity.toLowerCase()} label={f.severity} />
                          <span className="font-mono font-semibold text-forensic-teal">
                            {f.rule_id}
                          </span>
                          <span className="font-medium text-forensic-ink">{f.title}</span>
                        </div>
                        <span className="font-mono text-forensic-accent">+{f.risk_score}</span>
                      </div>
                      <p className="mt-1.5 text-forensic-secondary">
                        <span className="font-semibold text-forensic-ink">Observation: </span>
                        {f.observation}
                      </p>
                      <p className="mt-1 text-forensic-muted">
                        <span className="font-semibold text-forensic-secondary">Interpretation: </span>
                        {f.interpretation}
                      </p>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {f.supporting_record_references.map((ref, idx) => (
                          <Link
                            key={`${ref.record_id}-${idx}`}
                            to="/entities"
                            className="inline-flex items-center gap-1 rounded border border-forensic-border bg-forensic-bg px-2 py-0.5 font-mono text-[11px] text-forensic-teal hover:border-forensic-accent/40"
                          >
                            <FileText className="h-3 w-3" />
                            {ref.original_filename} [{ref.record_locator}]
                          </Link>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-forensic-muted">
                  No suspicious-pattern rules triggered for this case.
                </p>
              )}
            </div>

            <div className="grid gap-4 border-t border-forensic-border pt-4 md:grid-cols-2 text-xs">
              <div>
                <h3 className="mb-2 font-display font-semibold uppercase tracking-wider text-forensic-secondary">
                  5. Methodology &amp; Rules
                </h3>
                <ul className="space-y-1 text-forensic-muted">
                  {preview.methodology_notes.map((m, i) => (
                    <li key={i}>• {m}</li>
                  ))}
                </ul>
              </div>
              <div>
                <h3 className="mb-2 font-display font-semibold uppercase tracking-wider text-forensic-secondary">
                  6. Limitations &amp; Uncertainty
                </h3>
                <ul className="space-y-1 text-forensic-muted">
                  {preview.limitations_and_uncertainty.map((l, i) => (
                    <li key={i}>• {l}</li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
