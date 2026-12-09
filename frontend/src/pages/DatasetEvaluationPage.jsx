import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  Brain,
  Database,
  FlaskConical,
  Play,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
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
import { StatCard } from "../components/StatCard";
import { StatusBadge } from "../components/StatusBadge";
import { useNotifications } from "../hooks/useNotifications";
import { normalizeApiError } from "../services/api";
import { researchService } from "../services/researchService";
import { formatBytes, formatUtcTimestamp } from "../utils/formatters";

export function DatasetEvaluationPage() {
  const { notify } = useNotifications();

  const [datasets, setDatasets] = useState([]);
  const [isolationNotice, setIsolationNotice] = useState("");
  const [models, setModels] = useState([]);
  const [defaultModelId, setDefaultModelId] = useState("spacy_en_core_web_sm");
  const [benchmarks, setBenchmarks] = useState([]);
  const [experiments, setExperiments] = useState([]);

  const [selectedDatasetId, setSelectedDatasetId] = useState(null);
  const [datasetRecords, setDatasetRecords] = useState([]);
  const [loadingRecords, setLoadingRecords] = useState(false);

  const [selectedNlpModel, setSelectedNlpModel] = useState("spacy_en_core_web_sm");
  const [experimentType, setExperimentType] = useState("paysim_transactions");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busyAction, setBusyAction] = useState("");

  const loadWorkspace = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [dsData, modelData, benchData, expData] = await Promise.all([
        researchService.listDatasets(),
        researchService.listModels(),
        researchService.listBenchmarks(20),
        researchService.listAnomalyExperiments(20),
      ]);
      setDatasets(dsData.items || []);
      setIsolationNotice(dsData.isolation_notice || "");
      setModels(modelData.models || []);
      setDefaultModelId(modelData.default_model_id || "spacy_en_core_web_sm");
      setBenchmarks(benchData.items || []);
      setExperiments(expData.items || []);
    } catch (err) {
      setError(normalizeApiError(err, "Failed to load research datasets and benchmarks."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadWorkspace();
  }, [loadWorkspace]);

  async function handleProcessDataset(datasetId, sourceMode) {
    setBusyAction(`process-${datasetId}-${sourceMode}`);
    try {
      const res = await researchService.processDataset(datasetId, {
        source_mode: sourceMode,
        limit: 500,
      });
      notify({
        type: "success",
        title: "Dataset processed",
        message: `${res.dataset_id}: ${res.records_saved} saved (${res.duplicates_skipped} duplicates skipped) in ${res.processing_time_ms} ms.`,
      });
      await loadWorkspace();
      if (selectedDatasetId === datasetId) {
        await handleInspectRecords(datasetId);
      }
    } catch (err) {
      notify({
        type: "error",
        title: "Dataset processing failed",
        message: normalizeApiError(err, "Could not process selected dataset."),
      });
    } finally {
      setBusyAction("");
    }
  }

  async function handleInspectRecords(datasetId) {
    setSelectedDatasetId(datasetId);
    setLoadingRecords(true);
    try {
      const data = await researchService.listDatasetRecords(datasetId, { limit: 25 });
      setDatasetRecords(data.items || []);
    } catch (err) {
      notify({
        type: "error",
        title: "Record fetch failed",
        message: normalizeApiError(err, "Unable to fetch normalized dataset records."),
      });
    } finally {
      setLoadingRecords(false);
    }
  }

  async function handleRunNlpEvaluation() {
    setBusyAction("eval-nlp");
    try {
      const res = await researchService.evaluateNlp({
        model_id: selectedNlpModel,
        include_deterministic: true,
      });
      const count = res.benchmarks?.length || 0;
      notify({
        type: "success",
        title: "NLP benchmark completed",
        message: `Recorded ${count} benchmark run(s) against labelled evaluation corpus.`,
      });
      await loadWorkspace();
    } catch (err) {
      notify({
        type: "error",
        title: "NLP benchmark failed",
        message: normalizeApiError(err, "Unable to execute NLP benchmark."),
      });
    } finally {
      setBusyAction("");
    }
  }

  async function handleRunIsolationForest() {
    setBusyAction("eval-if");
    try {
      const res = await researchService.runIsolationForest({
        experiment_type: experimentType,
        contamination: 0.22,
      });
      notify({
        type: "success",
        title: "Anomaly experiment completed",
        message: `${res.experiment_type}: flagged ${res.anomaly_count} of ${res.sample_count} synthetic rows (${res.processing_time_ms} ms).`,
      });
      await loadWorkspace();
    } catch (err) {
      notify({
        type: "error",
        title: "Experiment failed",
        message: normalizeApiError(err, "Unable to execute Isolation Forest experiment."),
      });
    } finally {
      setBusyAction("");
    }
  }

  const latestCompletedBenchmark = benchmarks.find(
    (b) => b.availability_status === "available" && (b.per_entity_metrics || []).length > 0
  );
  const latestExperiment = experiments[0] || null;
  const availableModelsCount = models.filter((m) => m.availability_status === "available").length;
  const processedDatasetsCount = datasets.filter(
    (d) => d.processing_status && d.processing_status !== "not_downloaded"
  ).length;

  const datasetColumns = [
    {
      key: "dataset_name",
      label: "Dataset & Origin",
      render: (row) => (
        <div>
          <p className="font-medium text-forensic-ink">{row.dataset_name}</p>
          <p className="mt-0.5 font-mono text-xs text-forensic-muted">
            {row.dataset_id} · v{row.dataset_version}
          </p>
        </div>
      ),
    },
    {
      key: "data_classification",
      label: "Classification",
      render: (row) => (
        <div className="flex flex-col gap-1">
          <StatusBadge value={row.data_classification} />
          <span className="text-[11px] text-forensic-muted">
            {row.requires_authentication ? "Manual Auth Required" : "Public Terms"}
          </span>
        </div>
      ),
    },
    {
      key: "processing_status",
      label: "Status",
      render: (row) => <StatusBadge value={row.processing_status} />,
    },
    {
      key: "last_record_count",
      label: "Size & Records",
      render: (row) => (
        <div className="font-mono text-xs">
          <p className="text-forensic-ink">{row.last_record_count} normalized</p>
          <p className="text-forensic-muted">
            {row.original_file_size ? formatBytes(row.original_file_size) : "No file processed"}
          </p>
        </div>
      ),
    },
    {
      key: "sha256_checksum",
      label: "SHA-256 Checksum",
      render: (row) => (
        <span className="font-mono text-xs text-forensic-secondary">
          {row.sha256_checksum ? `${row.sha256_checksum.slice(0, 14)}…` : "Not Verified"}
        </span>
      ),
    },
    {
      key: "actions",
      label: "Actions",
      render: (row) => (
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={!row.sample_file_exists || busyAction === `process-${row.dataset_id}-sample`}
            onClick={() => handleProcessDataset(row.dataset_id, "sample")}
            className="inline-flex items-center gap-1 rounded-md border border-forensic-teal/40 bg-forensic-teal/10 px-2.5 py-1 text-xs font-medium text-forensic-teal transition-colors hover:bg-forensic-teal/20 disabled:opacity-50"
          >
            <Play className="h-3 w-3" />
            Sample
          </button>
          {row.raw_file_exists && (
            <button
              type="button"
              disabled={busyAction === `process-${row.dataset_id}-raw`}
              onClick={() => handleProcessDataset(row.dataset_id, "raw")}
              className="inline-flex items-center gap-1 rounded-md border border-forensic-accent/40 bg-forensic-accent/10 px-2.5 py-1 text-xs font-medium text-forensic-accent transition-colors hover:bg-forensic-accent/20 disabled:opacity-50"
            >
              Raw
            </button>
          )}
          <button
            type="button"
            onClick={() => handleInspectRecords(row.dataset_id)}
            className="rounded-md border border-forensic-border bg-forensic-surface px-2.5 py-1 text-xs text-forensic-secondary hover:border-forensic-accent/40 hover:text-forensic-ink"
          >
            Records
          </button>
        </div>
      ),
    },
  ];

  const modelColumns = [
    {
      key: "model_name",
      label: "Model",
      render: (row) => (
        <div>
          <div className="flex items-center gap-2">
            <span className="font-medium text-forensic-ink">{row.model_name}</span>
            {row.is_default && <StatusBadge value="planned" label="Default NLP" />}
          </div>
          <p className="mt-0.5 font-mono text-xs text-forensic-muted">
            {row.model_configuration?.model_identifier} ({row.backend})
          </p>
        </div>
      ),
    },
    {
      key: "mode",
      label: "Engine Type",
      render: (row) => (
        <StatusBadge
          value={row.is_deterministic ? "deterministic" : "experimental_ai"}
          label={row.is_deterministic ? "Deterministic" : "Experimental AI"}
        />
      ),
    },
    {
      key: "availability_status",
      label: "Availability & Version",
      render: (row) => (
        <div>
          <StatusBadge value={row.availability_status} />
          <p className="mt-1 font-mono text-[11px] text-forensic-muted">
            {row.model_version ? `v${row.model_version}` : row.unavailable_reason || "Not Installed"}
          </p>
        </div>
      ),
    },
    {
      key: "supported_entity_types",
      label: "Entity Classes",
      render: (row) => (
        <div className="flex flex-wrap gap-1">
          {(row.supported_entity_types || []).map((t) => (
            <span
              key={t}
              className="rounded bg-forensic-surface px-1.5 py-0.5 font-mono text-[11px] text-forensic-secondary"
            >
              {t}
            </span>
          ))}
        </div>
      ),
    },
  ];

  if (loading) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Datasets & Model Evaluation"
          subtitle="Isolated public benchmark ingestion, NLP Precision/Recall/F1 evaluation, and Isolation Forest research experiments."
          breadcrumbs={[
            { label: "Dashboard", to: "/" },
            { label: "Datasets & Evaluation" },
          ]}
        />
        <LoadingState label="Loading isolated research datasets and model registry..." />
      </div>
    );
  }

  if (error) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Datasets & Model Evaluation"
          subtitle="Isolated public benchmark ingestion, NLP Precision/Recall/F1 evaluation, and Isolation Forest research experiments."
          breadcrumbs={[
            { label: "Dashboard", to: "/" },
            { label: "Datasets & Evaluation" },
          ]}
        />
        <ErrorState message={error} onRetry={loadWorkspace} />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Datasets & Model Evaluation"
        subtitle="Reproducible dataset ingestion, NLP benchmarking, and Isolation Forest research experiments isolated from investigator cases."
        breadcrumbs={[
          { label: "Dashboard", to: "/" },
          { label: "Datasets & Evaluation" },
        ]}
        actions={
          <button
            type="button"
            onClick={loadWorkspace}
            className="inline-flex items-center gap-2 rounded-lg border border-forensic-border bg-forensic-surface px-3.5 py-2 text-xs font-medium text-forensic-ink hover:border-forensic-accent/40"
          >
            <RefreshCw className="h-3.5 w-3.5 text-forensic-teal" />
            Refresh Registry
          </button>
        }
      />

      {/* Explicit Data Provenance & Governance Banner */}
      <div className="rounded-xl border border-forensic-accent/35 bg-forensic-accent/5 p-4">
        <div className="flex items-start gap-3">
          <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-forensic-accent" />
          <div className="space-y-2 text-xs">
            <p className="font-semibold text-forensic-ink">
              Strict Data Isolation & Governance Boundary
            </p>
            <p className="text-forensic-secondary">
              {isolationNotice ||
                "Research datasets and synthetic evaluation benchmarks are isolated from investigator case evidence."}
            </p>
            <div className="flex flex-wrap gap-2 pt-1">
              <StatusBadge value="research_dataset" label="Research Dataset (Public Corpora)" />
              <StatusBadge value="synthetic_dataset" label="Synthetic Dataset (Labelled Fixtures)" />
              <StatusBadge value="deterministic" label="Investigator Evidence: Strictly Separate" />
              <StatusBadge value="experimental_ai" label="Experimental AI Output (Research Only)" />
            </div>
          </div>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          title="Registered Datasets"
          value={datasets.length}
          subtitle={`${processedDatasetsCount} processed in workspace`}
          icon={Database}
          accent="teal"
        />
        <StatCard
          title="Models Available"
          value={`${availableModelsCount}/${models.length}`}
          subtitle={`Default: ${defaultModelId}`}
          icon={Brain}
          accent="blue"
        />
        <StatCard
          title="NLP Benchmark Runs"
          value={benchmarks.length}
          subtitle={
            latestCompletedBenchmark?.overall_metrics
              ? `Latest F1: ${latestCompletedBenchmark.overall_metrics.f1_score}`
              : "No completed NLP runs yet"
          }
          icon={Activity}
          accent="amber"
        />
        <StatCard
          title="Anomaly Experiments"
          value={experiments.length}
          subtitle={
            latestExperiment
              ? `${latestExperiment.anomaly_count}/${latestExperiment.sample_count} flagged (research only)`
              : "Isolation Forest ready"
          }
          icon={FlaskConical}
          accent="teal"
        />
      </div>

      {/* Section 1: Research Dataset Manifests */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="font-display text-base font-semibold text-forensic-ink">
              Public Research Datasets Catalog
            </h2>
            <p className="text-xs text-forensic-secondary">
              Manual download required for gated corpora (CERT r4.2, PaySim, CIC-IDS2017). Sample runs use synthetic schema fixtures.
            </p>
          </div>
        </div>
        <DataTable
          columns={datasetColumns}
          rows={datasets}
          keyField="dataset_id"
          emptyState={<EmptyState title="No research dataset manifests registered." />}
        />

        {selectedDatasetId && (
          <div className="rounded-xl border border-forensic-border bg-forensic-card p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="font-display text-sm font-semibold text-forensic-ink">
                Normalized Records Preview: <span className="font-mono text-forensic-teal">{selectedDatasetId}</span>
              </h3>
              <button
                type="button"
                onClick={() => setSelectedDatasetId(null)}
                className="text-xs text-forensic-muted hover:text-forensic-ink"
              >
                Close Preview
              </button>
            </div>
            {loadingRecords ? (
              <LoadingState label="Loading normalized records..." />
            ) : datasetRecords.length === 0 ? (
              <EmptyState
                title="No processed records yet"
                description="Click 'Sample' on the dataset row above to parse representative records."
              />
            ) : (
              <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
                {datasetRecords.map((rec) => (
                  <div
                    key={rec.id}
                    className="rounded-lg border border-forensic-border bg-forensic-surface p-3 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono font-medium text-forensic-teal">
                        {rec.source_record_ref}
                      </span>
                      <div className="flex items-center gap-2">
                        <StatusBadge value={rec.data_origin} />
                        <StatusBadge value={rec.timestamp_quality} />
                        <span className="font-mono text-forensic-muted">
                          {rec.original_timestamp || "No timestamp"}
                        </span>
                      </div>
                    </div>
                    <pre className="mt-2 overflow-x-auto font-mono text-[11px] text-forensic-secondary">
                      {JSON.stringify(rec.fields, null, 2)}
                    </pre>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </section>

      {/* Section 2: NLP Model Registry & Entity Evaluation */}
      <section className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <div className="xl:col-span-7 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-display text-base font-semibold text-forensic-ink">
                NLP Model Registry & Entity Benchmark
              </h2>
              <p className="text-xs text-forensic-secondary">
                Probabilistic NER models are evaluated separately from CyberTrace AI&apos;s deterministic extractor.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <select
                value={selectedNlpModel}
                onChange={(e) => setSelectedNlpModel(e.target.value)}
                className="rounded-lg border border-forensic-border bg-forensic-surface px-3 py-1.5 text-xs text-forensic-ink"
              >
                {models.map((m) => (
                  <option key={m.model_id} value={m.model_id}>
                    {m.model_name} ({m.availability_status})
                  </option>
                ))}
              </select>
              <button
                type="button"
                disabled={busyAction === "eval-nlp"}
                onClick={handleRunNlpEvaluation}
                className="inline-flex items-center gap-1.5 rounded-lg bg-forensic-accent px-3 py-1.5 text-xs font-semibold text-forensic-bg transition-opacity hover:opacity-90 disabled:opacity-50"
              >
                <Play className="h-3.5 w-3.5" />
                Run Benchmark
              </button>
            </div>
          </div>

          <DataTable
            columns={modelColumns}
            rows={models}
            keyField="model_id"
          />

          <div className="rounded-xl border border-forensic-border bg-forensic-card p-4 space-y-3">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-forensic-secondary">
              Recorded Benchmark Runs (Precision / Recall / F1)
            </h3>
            {benchmarks.length === 0 ? (
              <EmptyState
                title="No NLP benchmarks recorded yet"
                description="Click 'Run Benchmark' to evaluate model availability and compute Precision, Recall, and F1 on labelled synthetic samples."
              />
            ) : (
              <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
                {benchmarks.map((run) => (
                  <div
                    key={run.id}
                    className="rounded-lg border border-forensic-border bg-forensic-surface p-3 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="font-medium text-forensic-ink">{run.model_name}</span>
                        <StatusBadge value={run.availability_status} />
                        <StatusBadge
                          value={run.is_deterministic ? "deterministic" : "experimental_ai"}
                          label={run.is_deterministic ? "Deterministic" : "Experimental AI"}
                        />
                      </div>
                      <span className="font-mono text-forensic-muted">
                        {run.processing_time_ms != null ? `${run.processing_time_ms} ms` : "Not Executed"}
                      </span>
                    </div>
                    {run.overall_metrics ? (
                      <div className="mt-2 flex flex-wrap gap-4 font-mono text-forensic-secondary">
                        <span>Precision: <strong className="text-forensic-teal">{run.overall_metrics.precision}</strong></span>
                        <span>Recall: <strong className="text-forensic-blue">{run.overall_metrics.recall}</strong></span>
                        <span>F1: <strong className="text-forensic-accent">{run.overall_metrics.f1_score}</strong></span>
                        <span>TP/FP/FN: {run.overall_metrics.tp}/{run.overall_metrics.fp}/{run.overall_metrics.fn}</span>
                      </div>
                    ) : (
                      <p className="mt-2 text-status-medium">
                        {run.error_message || "Unavailable in current environment — no fabricated metrics reported."}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Chart & Per-Entity Metrics */}
        <div className="xl:col-span-5 rounded-xl border border-forensic-border bg-forensic-card p-5 space-y-4">
          <div>
            <h3 className="font-display text-sm font-semibold text-forensic-ink">
              Per-Entity Evaluation Metrics
            </h3>
            <p className="mt-0.5 text-xs text-forensic-secondary">
              {latestCompletedBenchmark
                ? `${latestCompletedBenchmark.model_name} (${formatUtcTimestamp(latestCompletedBenchmark.created_at)})`
                : "Run a benchmark to visualize entity-class Precision, Recall, and F1."}
            </p>
          </div>
          {latestCompletedBenchmark?.per_entity_metrics?.length ? (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={latestCompletedBenchmark.per_entity_metrics}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#343443" />
                  <XAxis dataKey="entity_type" stroke="#A2A2B3" fontSize={11} />
                  <YAxis domain={[0, 1]} stroke="#A2A2B3" fontSize={11} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#22222F",
                      borderColor: "#343443",
                      color: "#F4F4F7",
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: "11px" }} />
                  <Bar dataKey="precision" name="Precision" fill="#00D6C9" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="recall" name="Recall" fill="#7C9CFF" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="f1_score" name="F1" fill="#F59E42" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyState title="No metric breakdown available yet" />
          )}
          <p className="rounded-lg border border-forensic-border bg-forensic-surface p-3 text-[11px] text-forensic-muted">
            Note: Confidence scores from different NLP architectures (spaCy statistical models vs Hugging Face BERT tokenizers vs deterministic rules) are never directly comparable.
          </p>
        </div>
      </section>

      {/* Section 3: Isolation Forest Anomaly Detection Experiments */}
      <section className="rounded-xl border border-forensic-border bg-forensic-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="font-display text-base font-semibold text-forensic-ink">
                Isolation Forest Anomaly Experiments
              </h2>
              <StatusBadge value="experimental_ai" label="Research Only" />
            </div>
            <p className="mt-0.5 text-xs text-forensic-secondary">
              Evaluate numeric transaction & login anomaly features on labelled synthetic baselines. Anomaly scores do NOT represent fraud probability.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <select
              value={experimentType}
              onChange={(e) => setExperimentType(e.target.value)}
              className="rounded-lg border border-forensic-border bg-forensic-surface px-3 py-1.5 text-xs text-forensic-ink"
            >
              <option value="paysim_transactions">PaySim Transactions Features</option>
              <option value="openssh_logins">OpenSSH Login Activity Features</option>
            </select>
            <button
              type="button"
              disabled={busyAction === "eval-if"}
              onClick={handleRunIsolationForest}
              className="inline-flex items-center gap-1.5 rounded-lg bg-forensic-teal px-3 py-1.5 text-xs font-semibold text-forensic-bg transition-opacity hover:opacity-90 disabled:opacity-50"
            >
              <FlaskConical className="h-3.5 w-3.5" />
              Run Experiment
            </button>
          </div>
        </div>

        {!latestExperiment ? (
          <EmptyState
            title="No Isolation Forest experiments recorded yet"
            description="Select a feature profile above and click 'Run Experiment' to inspect preprocessing, missing-value imputation, and labelled synthetic detection metrics."
          />
        ) : (
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3 text-xs">
              <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3">
                <p className="font-semibold text-forensic-secondary">Engine & Features</p>
                <p className="mt-1 font-mono text-forensic-teal">
                  {latestExperiment.model_name} (v{latestExperiment.model_version})
                </p>
                <p className="mt-1 font-mono text-[11px] text-forensic-muted">
                  {(latestExperiment.feature_names || []).join(", ")}
                </p>
              </div>
              <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3">
                <p className="font-semibold text-forensic-secondary">Preprocessing & Missing Values</p>
                <p className="mt-1 text-forensic-ink">{latestExperiment.missing_value_strategy}</p>
                <p className="mt-1 text-[11px] text-forensic-muted">
                  {latestExperiment.preprocessing_notes}
                </p>
              </div>
              <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3">
                <p className="font-semibold text-forensic-secondary">Synthetic Label Metrics</p>
                {latestExperiment.evaluation_metrics?.precision != null ? (
                  <div className="mt-1 flex flex-wrap gap-3 font-mono text-forensic-ink">
                    <span>P: {latestExperiment.evaluation_metrics.precision}</span>
                    <span>R: {latestExperiment.evaluation_metrics.recall}</span>
                    <span>F1: {latestExperiment.evaluation_metrics.f1_score}</span>
                    <span>AUC: {latestExperiment.evaluation_metrics.roc_auc}</span>
                  </div>
                ) : (
                  <p className="mt-1 text-status-medium">Research Only (insufficient ground-truth labels)</p>
                )}
                <p className="mt-1 text-[11px] text-forensic-muted">
                  Imputed missing cells: {latestExperiment.evaluation_metrics?.missing_values_imputed ?? 0}
                </p>
              </div>
            </div>

            <div className="rounded-lg border border-status-medium/30 bg-status-medium/5 p-3 text-xs text-forensic-secondary">
              {latestExperiment.disclaimer}
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
