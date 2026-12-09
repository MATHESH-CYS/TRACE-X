import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  ArrowUpDown,
  Calendar,
  Clock,
  HelpCircle,
  RefreshCw,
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
import { analysisService } from "../services/analysisService";
import { caseService } from "../services/caseService";
import { formatUtcTimestamp } from "../utils/formatters";

const EVENT_TYPE_OPTIONS = [
  { value: "", label: "All Event Types" },
  { value: "AUTH_FAILED", label: "AUTH_FAILED" },
  { value: "AUTH_SUCCESS", label: "AUTH_SUCCESS" },
  { value: "TRANSACTION", label: "TRANSACTION" },
  { value: "EMAIL_ACTIVITY", label: "EMAIL_ACTIVITY" },
  { value: "NETWORK_FLOW", label: "NETWORK_FLOW" },
  { value: "JSON_ACTIVITY", label: "JSON_ACTIVITY" },
  { value: "LOG_EVENT", label: "LOG_EVENT" },
  { value: "TEXT_RECORD", label: "TEXT_RECORD" },
];

export function EventTimelinePage() {
  const { activeCase, setActiveCase } = useCaseContext();

  const [cases, setCases] = useState([]);
  const [casesLoading, setCasesLoading] = useState(true);

  const [timelineData, setTimelineData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [eventType, setEventType] = useState("");
  const [sourceFile, setSourceFile] = useState("");
  const [sortOrder, setSortOrder] = useState("asc");
  const [showUncomparable, setShowUncomparable] = useState(true);

  const [selectedEvent, setSelectedEvent] = useState(null);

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

  const loadTimeline = useCallback(async () => {
    if (!activeCase?.id) {
      setTimelineData(null);
      setError(null);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const resp = await analysisService.getTimeline(activeCase.id, {
        startDate: startDate ? new Date(startDate).toISOString() : undefined,
        endDate: endDate ? new Date(endDate).toISOString() : undefined,
        eventType: eventType || undefined,
        sourceFile: sourceFile || undefined,
        sortOrder,
        includeUncomparable: true,
        limit: 200,
      });
      setTimelineData(resp);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [activeCase?.id, startDate, endDate, eventType, sourceFile, sortOrder]);

  useEffect(() => {
    loadCases();
  }, [loadCases]);

  useEffect(() => {
    loadTimeline();
  }, [loadTimeline]);

  const sourceFiles = useMemo(() => {
    const names = new Set();
    (timelineData?.items || []).forEach((e) => names.add(e.original_filename));
    (timelineData?.uncomparable_items || []).forEach((e) =>
      names.add(e.original_filename)
    );
    return Array.from(names).sort();
  }, [timelineData]);

  const columns = [
    {
      key: "normalized_timestamp",
      label: "Timestamp (UTC)",
      render: (row) => (
        <div>
          <p className="font-mono text-xs font-semibold text-forensic-teal">
            {row.normalized_timestamp
              ? formatUtcTimestamp(row.normalized_timestamp)
              : "Uncomparable"}
          </p>
          {row.original_timestamp && (
            <p className="mt-0.5 font-mono text-[10px] text-forensic-muted">
              Orig: {row.original_timestamp}
              {row.timezone_info ? ` (${row.timezone_info})` : ""}
            </p>
          )}
        </div>
      ),
    },
    {
      key: "timestamp_quality",
      label: "TS Quality",
      render: (row) => (
        <StatusBadge
          value={row.timestamp_quality.toLowerCase()}
          label={row.timestamp_quality}
        />
      ),
    },
    {
      key: "event_type",
      label: "Event Type",
      render: (row) => (
        <span className="rounded border border-forensic-border bg-forensic-surface px-2 py-0.5 font-mono text-xs text-forensic-blue">
          {row.event_type}
        </span>
      ),
    },
    {
      key: "original_filename",
      label: "Source",
      render: (row) => (
        <div>
          <p className="font-mono text-xs text-forensic-ink">{row.original_filename}</p>
          <p className="font-mono text-[10px] text-forensic-teal">
            {row.source_record_locator}
          </p>
        </div>
      ),
    },
    {
      key: "associated_entities",
      label: "Entities",
      render: (row) => (
        <div className="flex flex-wrap gap-1">
          {(row.associated_entities || []).length > 0 ? (
            row.associated_entities.map((ent) => (
              <span
                key={ent.entity_id}
                className="rounded border border-forensic-border bg-forensic-bg px-1.5 py-0.5 font-mono text-[10px] text-forensic-secondary"
              >
                {ent.entity_type}: {ent.normalized_value}
              </span>
            ))
          ) : (
            <span className="text-xs text-forensic-muted">—</span>
          )}
        </div>
      ),
    },
    {
      key: "description",
      label: "Event Details",
      render: (row) => (
        <p className="max-w-md truncate font-mono text-xs text-forensic-secondary">
          {row.description}
        </p>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Event Timeline"
        subtitle="Chronological reconstruction of events with explicit timezone quality flags."
        breadcrumbs={[{ label: "Dashboard", to: "/" }, { label: "Event Timeline" }]}
        actions={
          activeCase && (
            <button
              type="button"
              onClick={loadTimeline}
              className="inline-flex items-center gap-2 rounded-lg border border-forensic-border bg-forensic-card px-3.5 py-2 text-xs font-medium text-forensic-ink hover:bg-forensic-elevated"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh Timeline
            </button>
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
                Select an investigation case to inspect timeline reconstruction.
              </p>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <select
              aria-label="Select active case for timeline"
              value={activeCase?.id || ""}
              disabled={casesLoading}
              onChange={(e) => {
                const chosen = cases.find((c) => c.id === e.target.value);
                setActiveCase(chosen || null);
                setSelectedEvent(null);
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
              to="/findings"
              className="rounded-lg border border-forensic-border bg-forensic-elevated px-3 py-2 text-xs font-medium text-forensic-ink hover:border-forensic-accent/40"
            >
              Suspicious Findings →
            </Link>
          </div>
        </div>
      </div>

      {activeCase && timelineData && (
        <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard
            title="Comparable Events"
            value={timelineData.comparable_count}
            subtitle="Explicit timezone -> UTC ordered"
            icon={Clock}
            accent="teal"
          />
          <StatCard
            title="Ambiguous Timestamps"
            value={timelineData.ambiguous_count}
            subtitle="No timezone / ambiguous format"
            icon={HelpCircle}
            accent="amber"
          />
          <StatCard
            title="Missing Timestamps"
            value={timelineData.missing_count}
            subtitle="Records without timestamp"
            icon={Calendar}
            accent="blue"
          />
          <StatCard
            title="Invalid Timestamps"
            value={timelineData.invalid_count}
            subtitle="Malformed date strings flagged"
            icon={AlertCircle}
            accent="amber"
          />
        </div>
      )}

      {activeCase && (
        <>
          <div className="mb-4 grid gap-3 rounded-xl border border-forensic-border bg-forensic-card p-4 sm:grid-cols-2 lg:grid-cols-5">
            <div>
              <label className="mb-1 block text-[11px] text-forensic-muted">
                From (UTC/Local)
              </label>
              <input
                type="datetime-local"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="w-full rounded-lg border border-forensic-border bg-forensic-bg px-2.5 py-1.5 text-xs text-forensic-ink focus:border-forensic-accent focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-[11px] text-forensic-muted">
                To (UTC/Local)
              </label>
              <input
                type="datetime-local"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                className="w-full rounded-lg border border-forensic-border bg-forensic-bg px-2.5 py-1.5 text-xs text-forensic-ink focus:border-forensic-accent focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-[11px] text-forensic-muted">
                Event Type
              </label>
              <select
                value={eventType}
                onChange={(e) => setEventType(e.target.value)}
                className="w-full rounded-lg border border-forensic-border bg-forensic-bg px-2.5 py-1.5 text-xs text-forensic-ink focus:border-forensic-accent focus:outline-none"
              >
                {EVENT_TYPE_OPTIONS.map((opt) => (
                  <option key={opt.label} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[11px] text-forensic-muted">
                Source File
              </label>
              <select
                value={sourceFile}
                onChange={(e) => setSourceFile(e.target.value)}
                className="w-full rounded-lg border border-forensic-border bg-forensic-bg px-2.5 py-1.5 text-xs text-forensic-ink focus:border-forensic-accent focus:outline-none"
              >
                <option value="">All Files</option>
                {sourceFiles.map((fn) => (
                  <option key={fn} value={fn}>
                    {fn}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-end gap-2">
              <button
                type="button"
                onClick={() =>
                  setSortOrder((prev) => (prev === "asc" ? "desc" : "asc"))
                }
                className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-forensic-border bg-forensic-elevated px-3 py-1.5 text-xs font-medium text-forensic-ink hover:border-forensic-accent/40"
              >
                <ArrowUpDown className="h-3.5 w-3.5 text-forensic-teal" />
                {sortOrder === "asc" ? "Oldest First" : "Newest First"}
              </button>
            </div>
          </div>

          {loading && <LoadingState message="Reconstructing chronological timeline..." />}
          {!loading && error && <ErrorState message={error} onRetry={loadTimeline} />}
          {!loading && !error && timelineData && (
            <>
              <DataTable
                columns={columns}
                rows={timelineData.items}
                keyField="event_id"
                onRowClick={setSelectedEvent}
                emptyState={
                  <EmptyState
                    icon={Clock}
                    title="No comparable timeline events found"
                    description="Run analysis on uploaded evidence containing valid timezone-aware timestamps, or inspect flagged uncomparable events below."
                    action={
                      <Link
                        to="/entities"
                        className="inline-flex items-center gap-2 rounded-lg bg-forensic-accent px-4 py-2 text-xs font-semibold text-forensic-bg hover:bg-status-high"
                      >
                        Go to Entity Explorer &amp; Analyze
                      </Link>
                    }
                  />
                }
              />

              {timelineData.uncomparable_items?.length > 0 && (
                <div className="mt-8">
                  <div className="mb-3 flex items-center justify-between">
                    <div>
                      <h2 className="font-display text-sm font-semibold uppercase tracking-wider text-status-medium">
                        Uncomparable / Flagged Events ({timelineData.uncomparable_items.length})
                      </h2>
                      <p className="text-xs text-forensic-muted">
                        Excluded from chronological sorting because timezone is unknown, format is ambiguous, or timestamp is missing/invalid.
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => setShowUncomparable((prev) => !prev)}
                      className="rounded-lg border border-forensic-border bg-forensic-card px-3 py-1.5 text-xs text-forensic-secondary hover:text-forensic-ink"
                    >
                      {showUncomparable ? "Hide" : "Show"}
                    </button>
                  </div>
                  {showUncomparable && (
                    <DataTable
                      columns={columns}
                      rows={timelineData.uncomparable_items}
                      keyField="event_id"
                      onRowClick={setSelectedEvent}
                    />
                  )}
                </div>
              )}
            </>
          )}
        </>
      )}

      {selectedEvent && (
        <div className="mt-6 rounded-xl border border-forensic-accent/35 bg-forensic-card p-5">
          <div className="mb-3 flex items-start justify-between gap-3 border-b border-forensic-border pb-3">
            <div>
              <div className="flex items-center gap-2">
                <span className="font-mono text-xs font-semibold text-forensic-blue">
                  {selectedEvent.event_type}
                </span>
                <StatusBadge
                  value={selectedEvent.timestamp_quality.toLowerCase()}
                  label={selectedEvent.timestamp_quality}
                />
              </div>
              <p className="mt-1 font-mono text-xs text-forensic-muted">
                {selectedEvent.original_filename} • {selectedEvent.source_record_locator}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setSelectedEvent(null)}
              aria-label="Close event details"
              className="rounded-md p-1 text-forensic-muted hover:bg-forensic-elevated hover:text-forensic-ink"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          <dl className="grid gap-3 text-xs sm:grid-cols-3">
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3">
              <dt className="text-forensic-muted">Original Timestamp</dt>
              <dd className="mt-1 font-mono text-forensic-ink">
                {selectedEvent.original_timestamp || "None"}
              </dd>
            </div>
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3">
              <dt className="text-forensic-muted">Normalized UTC</dt>
              <dd className="mt-1 font-mono text-forensic-teal">
                {selectedEvent.normalized_timestamp
                  ? formatUtcTimestamp(selectedEvent.normalized_timestamp)
                  : "Not comparable"}
              </dd>
            </div>
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3">
              <dt className="text-forensic-muted">Timezone Info</dt>
              <dd className="mt-1 font-mono text-forensic-ink">
                {selectedEvent.timezone_info || "None"}
              </dd>
            </div>
            <div className="rounded-lg border border-forensic-border bg-forensic-surface p-3 sm:col-span-3">
              <dt className="text-forensic-muted">Full Event Description</dt>
              <dd className="mt-1 break-all font-mono text-forensic-ink">
                {selectedEvent.description}
              </dd>
            </div>
          </dl>
        </div>
      )}
    </div>
  );
}
