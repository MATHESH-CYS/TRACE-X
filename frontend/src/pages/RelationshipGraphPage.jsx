import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Background,
  Controls,
  MarkerType,
  MiniMap,
  ReactFlow,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import {
  FileCode2,
  Filter,
  Network,
  RefreshCw,
  Search,
  X,
} from "lucide-react";
import { Link } from "react-router-dom";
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

const NODE_TYPE_META = {
  EVIDENCE_FILE: { label: "Evidence File", color: "#14B8A6", bg: "#0F2928" },
  EMAIL: { label: "Email", color: "#38BDF8", bg: "#0E2439" },
  IP: { label: "IP Address", color: "#2DD4BF", bg: "#10282C" },
  URL: { label: "URL", color: "#818CF8", bg: "#1B1E3D" },
  PHONE: { label: "Phone", color: "#FBBF24", bg: "#2B2210" },
  TRANSACTION_ID: { label: "Transaction ID", color: "#FB7185", bg: "#2D1520" },
};

const ALL_NODE_TYPES = Object.keys(NODE_TYPE_META);

export function RelationshipGraphPage() {
  const { activeCase, setActiveCase } = useCaseContext();
  const { notify } = useNotifications();

  const [cases, setCases] = useState([]);
  const [casesLoading, setCasesLoading] = useState(true);

  const [graphData, setGraphData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const [selectedNodeTypes, setSelectedNodeTypes] = useState([]);
  const [searchTerm, setSearchTerm] = useState("");
  const [maxNodes, setMaxNodes] = useState(150);

  const [selectedNode, setSelectedNode] = useState(null);
  const [selectedEdge, setSelectedEdge] = useState(null);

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

  const loadGraph = useCallback(async () => {
    if (!activeCase?.id) {
      setGraphData(null);
      setError(null);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const resp = await analysisService.getRelationshipGraph(activeCase.id, {
        nodeTypes: selectedNodeTypes,
        search: searchTerm,
        maxNodes,
      });
      setGraphData(resp);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [activeCase?.id, selectedNodeTypes, searchTerm, maxNodes]);

  useEffect(() => {
    loadCases();
  }, [loadCases]);

  useEffect(() => {
    loadGraph();
  }, [loadGraph]);

  const connectedNodeIds = useMemo(() => {
    const connected = new Set();
    if (!graphData) return connected;
    if (selectedNode) {
      connected.add(selectedNode.id);
      graphData.edges.forEach((e) => {
        if (e.source === selectedNode.id) connected.add(e.target);
        if (e.target === selectedNode.id) connected.add(e.source);
      });
    } else if (selectedEdge) {
      connected.add(selectedEdge.source);
      connected.add(selectedEdge.target);
    }
    return connected;
  }, [graphData, selectedNode, selectedEdge]);

  const rfNodes = useMemo(() => {
    if (!graphData?.nodes) return [];
    const hasHighlight = Boolean(selectedNode || selectedEdge);

    return graphData.nodes.map((node) => {
      const meta = NODE_TYPE_META[node.node_type] || NODE_TYPE_META.IP;
      const isSelected = selectedNode?.id === node.id;
      const isConnected = connectedNodeIds.has(node.id);
      const dimmed = hasHighlight && !isConnected;

      return {
        id: node.id,
        position: node.position,
        data: {
          label: `${meta.label}\n${node.display_label}`,
          rawNode: node,
        },
        style: {
          background: meta.bg,
          color: "#F8FAFC",
          border: isSelected
            ? `2px solid #FFFFFF`
            : `1.5px solid ${meta.color}`,
          borderRadius: "10px",
          padding: "8px 10px",
          fontSize: "11px",
          fontFamily: "JetBrains Mono, ui-monospace, monospace",
          whiteSpace: "pre-wrap",
          width: 195,
          opacity: dimmed ? 0.25 : 1,
          boxShadow: isSelected ? `0 0 0 3px ${meta.color}44` : "none",
        },
      };
    });
  }, [graphData, selectedNode, selectedEdge, connectedNodeIds]);

  const rfEdges = useMemo(() => {
    if (!graphData?.edges) return [];
    const hasHighlight = Boolean(selectedNode || selectedEdge);

    return graphData.edges.map((edge) => {
      const isSelected = selectedEdge?.id === edge.id;
      const touchesNode =
        selectedNode &&
        (edge.source === selectedNode.id || edge.target === selectedNode.id);
      const active = isSelected || touchesNode;
      const dimmed = hasHighlight && !active;

      return {
        id: edge.id,
        source: edge.source,
        target: edge.target,
        label: edge.edge_type,
        animated: Boolean(active),
        markerEnd: {
          type: MarkerType.ArrowClosed,
          color: active ? "#14B8A6" : "#475569",
        },
        style: {
          stroke: isSelected ? "#F8FAFC" : active ? "#14B8A6" : "#475569",
          strokeWidth: active ? 2.2 : 1.2,
          opacity: dimmed ? 0.2 : 0.9,
        },
        labelStyle: {
          fill: active ? "#E2E8F0" : "#94A3B8",
          fontSize: 9,
          fontFamily: "JetBrains Mono, ui-monospace, monospace",
        },
        labelBgStyle: {
          fill: "#0D1424",
          fillOpacity: 0.85,
        },
        data: { rawEdge: edge },
      };
    });
  }, [graphData, selectedNode, selectedEdge]);

  const toggleNodeType = (type) => {
    setSelectedNodeTypes((prev) =>
      prev.includes(type) ? prev.filter((item) => item !== type) : [...prev, type]
    );
  };

  const handleInspectRecord = async (ref) => {
    setRecordsLoading(true);
    setHighlightedRecordId(ref.record_id || null);
    try {
      const data = await analysisService.getEvidenceRecords(ref.evidence_id, {
        analysisRunId: graphData?.analysis_run_id,
      });
      setSourceRecords({
        filename: ref.original_filename,
        targetLocator: ref.record_locator || "File level",
        records: data.items || [],
      });
    } catch (err) {
      notify({
        type: "error",
        title: "Evidence Record Lookup Failed",
        message: err.message,
      });
    } finally {
      setRecordsLoading(false);
    }
  };

  const activeInspection = selectedNode
    ? {
        kind: "node",
        title: selectedNode.display_label,
        badge: selectedNode.node_type,
        subtitle: `Connected edges (degree): ${selectedNode.degree}`,
        refs: selectedNode.supporting_references || [],
        metadata: selectedNode.metadata || {},
      }
    : selectedEdge
    ? {
        kind: "edge",
        title: selectedEdge.edge_type,
        badge: `${selectedEdge.weight} ref(s)`,
        subtitle: selectedEdge.explanation,
        refs: selectedEdge.supporting_references || [],
        metadata: {},
      }
    : null;

  return (
    <div>
      <PageHeader
        title="Relationship Graph"
        subtitle="Interactive NetworkX & React Flow graph built strictly from persisted evidence occurrences and correlations."
        breadcrumbs={[
          { label: "Dashboard", to: "/" },
          { label: "Relationship Graph" },
        ]}
        actions={
          activeCase && (
            <button
              type="button"
              onClick={loadGraph}
              className="inline-flex items-center gap-2 rounded-lg border border-forensic-border bg-forensic-card px-3.5 py-2 text-xs font-medium text-slate-200 hover:bg-forensic-elevated"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh Graph
            </button>
          )
        }
      />

      <div className="mb-5 rounded-xl border border-forensic-border bg-forensic-card p-4">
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
                Select an investigation case to visualize its relationship graph.
              </p>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <select
              aria-label="Select active case for graph"
              value={activeCase?.id || ""}
              disabled={casesLoading}
              onChange={(e) => {
                const chosen = cases.find((c) => c.id === e.target.value);
                setActiveCase(chosen || null);
                setSelectedNode(null);
                setSelectedEdge(null);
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
              to="/reports"
              className="rounded-lg border border-forensic-border bg-forensic-elevated px-3 py-2 text-xs font-medium text-slate-200 hover:text-white"
            >
              Investigation Report →
            </Link>
          </div>
        </div>
      </div>

      {activeCase && (
        <div className="mb-4 space-y-3 rounded-xl border border-forensic-border bg-forensic-card p-4">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="mr-1 inline-flex items-center gap-1 text-xs text-slate-400">
                <Filter className="h-3.5 w-3.5" />
                Node Types:
              </span>
              {ALL_NODE_TYPES.map((type) => {
                const active = selectedNodeTypes.includes(type);
                const meta = NODE_TYPE_META[type];
                return (
                  <button
                    key={type}
                    type="button"
                    onClick={() => toggleNodeType(type)}
                    className={`rounded-lg border px-2.5 py-1 text-xs font-medium transition-colors ${
                      active
                        ? "border-teal-400 bg-teal-500/15 text-teal-200"
                        : "border-forensic-border bg-forensic-surface text-slate-300 hover:bg-forensic-elevated"
                    }`}
                  >
                    <span
                      className="mr-1.5 inline-block h-2 w-2 rounded-full"
                      style={{ backgroundColor: meta.color }}
                    />
                    {meta.label}
                  </button>
                );
              })}
              {selectedNodeTypes.length > 0 && (
                <button
                  type="button"
                  onClick={() => setSelectedNodeTypes([])}
                  className="ml-1 text-xs text-slate-400 hover:text-white"
                >
                  Clear
                </button>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-500" />
                <input
                  type="text"
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  placeholder="Search node label or filename..."
                  className="rounded-lg border border-forensic-border bg-forensic-bg py-1.5 pl-8 pr-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-teal-500 focus:outline-none"
                />
              </div>

              <select
                aria-label="Graph max nodes limit"
                value={maxNodes}
                onChange={(e) => setMaxNodes(Number(e.target.value))}
                className="rounded-lg border border-forensic-border bg-forensic-bg px-2.5 py-1.5 text-xs text-slate-100 focus:border-teal-500 focus:outline-none"
              >
                <option value={50}>Limit: 50 nodes</option>
                <option value={150}>Limit: 150 nodes</option>
                <option value={300}>Limit: 300 nodes</option>
              </select>
            </div>
          </div>

          {graphData?.truncated && (
            <p className="text-xs text-amber-300">
              Displaying top {graphData.nodes.length} of {graphData.total_available_nodes} nodes (large graph limit applied). Use filters or increase the node limit to inspect subsets.
            </p>
          )}
        </div>
      )}

      {activeCase && loading && (
        <LoadingState message="Building NetworkX relationship graph..." />
      )}
      {activeCase && !loading && error && (
        <ErrorState message={error} onRetry={loadGraph} />
      )}

      {activeCase && !loading && !error && graphData && graphData.nodes.length === 0 && (
        <EmptyState
          icon={Network}
          title="No graph nodes available for this case"
          description="Upload evidence files and run analysis to generate traceable entity and evidence relationship nodes."
          action={
            <Link
              to="/entities"
              className="inline-flex items-center gap-2 rounded-lg bg-teal-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-teal-400"
            >
              Analyze Evidence
            </Link>
          }
        />
      )}

      {activeCase && !loading && !error && graphData && graphData.nodes.length > 0 && (
        <div className="grid gap-5 lg:grid-cols-3">
          <div className="h-[540px] overflow-hidden rounded-xl border border-forensic-border bg-forensic-surface lg:col-span-2">
            <ReactFlow
              nodes={rfNodes}
              edges={rfEdges}
              fitView
              onNodeClick={(_, node) => {
                setSelectedNode(node.data.rawNode);
                setSelectedEdge(null);
                setSourceRecords(null);
              }}
              onEdgeClick={(_, edge) => {
                setSelectedEdge(edge.data.rawEdge);
                setSelectedNode(null);
                setSourceRecords(null);
              }}
              onPaneClick={() => {
                setSelectedNode(null);
                setSelectedEdge(null);
              }}
            >
              <Background color="#1E293B" gap={18} />
              <Controls />
              <MiniMap
                nodeColor={(n) => {
                  const type = n.data?.rawNode?.node_type;
                  return NODE_TYPE_META[type]?.color || "#14B8A6";
                }}
                maskColor="rgba(7, 11, 20, 0.75)"
                style={{ backgroundColor: "#0D1424" }}
              />
            </ReactFlow>
          </div>

          <div className="flex h-[540px] flex-col rounded-xl border border-forensic-border bg-forensic-card p-4">
            <div className="mb-3 flex items-center justify-between border-b border-forensic-border pb-2.5">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-200">
                {activeInspection ? "Selection Inspector" : "Graph Overview"}
              </h2>
              {activeInspection && (
                <button
                  type="button"
                  onClick={() => {
                    setSelectedNode(null);
                    setSelectedEdge(null);
                  }}
                  aria-label="Clear graph selection"
                  className="rounded p-1 text-slate-400 hover:bg-forensic-elevated hover:text-white"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              )}
            </div>

            {!activeInspection ? (
              <div className="space-y-4 text-xs text-slate-300">
                <p className="text-slate-400">
                  Click any node or edge in the React Flow canvas to highlight connected nodes and inspect supporting evidence records.
                </p>
                <div>
                  <p className="mb-1.5 font-semibold text-slate-200">
                    Visible Nodes ({graphData.nodes.length})
                  </p>
                  <div className="space-y-1">
                    {Object.entries(graphData.node_type_counts || {}).map(([k, v]) => (
                      <div key={k} className="flex justify-between font-mono">
                        <span className="text-slate-400">{k}</span>
                        <span className="text-teal-300">{v}</span>
                      </div>
                    ))}
                  </div>
                </div>
                <div>
                  <p className="mb-1.5 font-semibold text-slate-200">
                    Supported Edges ({graphData.edges.length})
                  </p>
                  <div className="space-y-1">
                    {Object.entries(graphData.edge_type_counts || {}).map(([k, v]) => (
                      <div key={k} className="flex justify-between font-mono">
                        <span className="text-slate-400">{k}</span>
                        <span className="text-sky-300">{v}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            ) : (
              <div className="flex-1 space-y-3 overflow-y-auto pr-1 text-xs">
                <div>
                  <StatusBadge
                    value={activeInspection.badge.toLowerCase()}
                    label={activeInspection.badge}
                  />
                  <p className="mt-2 break-all font-mono text-sm font-semibold text-teal-300">
                    {activeInspection.title}
                  </p>
                  <p className="mt-1 leading-relaxed text-slate-300">
                    {activeInspection.subtitle}
                  </p>
                </div>

                {Object.keys(activeInspection.metadata).length > 0 && (
                  <div className="rounded-lg border border-forensic-border bg-forensic-surface p-2.5">
                    {Object.entries(activeInspection.metadata).map(([k, v]) => (
                      <div key={k} className="flex justify-between gap-2 py-0.5 font-mono text-[11px]">
                        <span className="text-slate-400">{k}:</span>
                        <span className="truncate text-slate-200">
                          {Array.isArray(v) ? v.join(", ") : String(v)}
                        </span>
                      </div>
                    ))}
                  </div>
                )}

                <div>
                  <p className="mb-2 font-semibold uppercase tracking-wider text-slate-300">
                    Supporting Evidence ({activeInspection.refs.length})
                  </p>
                  <div className="space-y-2">
                    {activeInspection.refs.map((ref, idx) => (
                      <div
                        key={`${ref.evidence_id}-${ref.record_id || idx}`}
                        className="rounded-lg border border-forensic-border bg-forensic-surface p-2.5"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono font-semibold text-slate-100">
                            {ref.original_filename}
                          </span>
                          {ref.record_locator && (
                            <span className="rounded border border-teal-500/30 bg-teal-500/10 px-1.5 py-0.5 font-mono text-[10px] text-teal-300">
                              {ref.record_locator}
                            </span>
                          )}
                        </div>
                        {ref.context && (
                          <p className="mt-1 break-all font-mono text-[11px] text-slate-400">
                            {ref.context}
                          </p>
                        )}
                        <button
                          type="button"
                          onClick={() => handleInspectRecord(ref)}
                          className="mt-2 inline-flex items-center gap-1 rounded border border-forensic-border bg-forensic-elevated px-2 py-1 text-[11px] text-slate-200 hover:border-teal-500/40 hover:text-white"
                        >
                          <FileCode2 className="h-3 w-3 text-teal-400" />
                          Open Evidence Record
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}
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
                Source Record Navigation — {sourceRecords.filename}
              </h3>
              <p className="mt-0.5 font-mono text-xs text-blue-300">
                Locator: {sourceRecords.targetLocator}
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
          <div className="max-h-80 space-y-2 overflow-y-auto pr-1">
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
