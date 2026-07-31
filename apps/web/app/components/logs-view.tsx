"use client";

import {
  AlertCircle,
  ArrowDown,
  BarChart3,
  ChevronDown,
  ChevronRight,
  Clock3,
  Copy,
  Download,
  ExternalLink,
  Filter,
  GitBranch,
  Layers3,
  RefreshCw,
  Search,
  TriangleAlert,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import {
  apiError,
  copyTextToClipboard,
  downloadJson,
  formatCost,
  formatDuration,
  formatNumber,
  orderSpansForWaterfall,
  periodValues,
  typeClass,
  typeLabels,
  type LogsResponse,
  type Span,
} from "@/app/lib/audit-agent";
import { ExportMenu } from "@/app/components/export-menu";
import { IconButton, SpanIcon, StatusBadge, TimestampDisplay } from "@/app/components/common";

function FilterBar({
  search,
  setSearch,
  type,
  setType,
  range,
  setRange,
  onRefresh,
  refreshing,
}: {
  search: string;
  setSearch: (value: string) => void;
  type: string;
  setType: (value: string) => void;
  range: string;
  setRange: (value: string) => void;
  onRefresh: () => void;
  refreshing: boolean;
}) {
  return (
    <div className="filter-bar">
      <div className="search-wrap">
        <Search size={16} />
        <input
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder="Search database logs, traces, models..."
        />
      </div>
      <div className="filter-separator" />
      <div className="select-wrap">
        <Clock3 size={15} />
        <select value={range} onChange={(event) => setRange(event.target.value)}>
          {["Last 1 hour", "Last 24 hours", "Last 7 days", "Last 30 days", "All time"].map((item) => (
            <option key={item}>{item}</option>
          ))}
        </select>
        <ChevronDown size={14} />
      </div>
      <div className="select-wrap">
        <Filter size={15} />
        <select value={type} onChange={(event) => setType(event.target.value)}>
          <option value="">All types</option>
          {Object.entries(typeLabels).map(([value, label]) => (
            <option value={value} key={value}>
              {label}
            </option>
          ))}
        </select>
        <ChevronDown size={14} />
      </div>
      <IconButton label="Refresh logs" onClick={onRefresh} disabled={refreshing}>
        <RefreshCw size={15} className={refreshing ? "spin" : ""} />
      </IconButton>
    </div>
  );
}

function SpanRow({
  span,
  selected,
  onSelect,
}: {
  span: Span;
  selected: boolean;
  onSelect: () => void;
}) {
  const color = typeClass[span.event_type] ?? "yellow";

  return (
    <button type="button" className={`span-row ${selected ? "selected" : ""}`} onClick={onSelect}>
      <div className="row-timestamp">
        <TimestampDisplay value={span.started_at} />
      </div>
      <div className="row-main" style={{ paddingLeft: `${span.depth * 22}px` }}>
        <span className={`tree-line ${span.depth > 0 ? "child" : ""}`} />
        {span.depth > 0 ? (
          <ChevronRight size={13} className="row-chevron" />
        ) : (
          <span className="trace-chevron">
            <ChevronDown size={13} />
          </span>
        )}
        <span className={`type-icon ${color}`}>
          <SpanIcon type={span.event_type} />
        </span>
        <span className="row-name">{span.name}</span>
        {span.status === "error" && <TriangleAlert size={13} className="error-icon" />}
      </div>
      <div className="row-type">
        <span className={`type-label ${color}`}>{typeLabels[span.event_type] ?? span.event_type}</span>
      </div>
      <div className="row-model">{span.model ?? "-"}</div>
      <div className="row-duration">{formatDuration(span.duration_ms)}</div>
      <div className="row-cost">{formatCost(span.cost_usd)}</div>
      <div className="row-status">
        <StatusBadge status={span.status} />
      </div>
    </button>
  );
}

function formatCodeValue(value: unknown) {
  if (value == null) return "null";
  if (typeof value === "string") return value;

  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

function CodeBlockField({ label, value }: { label: string; value: unknown }) {
  return (
    <div className="detail-code-field">
      <label>{label}</label>
      <pre className="detail-code-view">{formatCodeValue(value)}</pre>
    </div>
  );
}

function DetailPanel({ span, onViewTrace }: { span?: Span; onViewTrace: () => void }) {
  const [copyState, setCopyState] = useState<"idle" | "copied">("idle");

  useEffect(() => {
    setCopyState("idle");
  }, [span?.id]);

  if (!span) {
    return (
      <div className="detail-empty">
        <div className="empty-icon">
          <Layers3 size={20} />
        </div>
        <strong>Select a span to inspect</strong>
        <span>Choose a database-backed log row to see its details.</span>
      </div>
    );
  }

  const handleCopySpanId = async () => {
    const copied = await copyTextToClipboard(span.id);
    if (!copied) {
      window.alert("Could not copy the span ID.");
      return;
    }

    setCopyState("copied");
    window.setTimeout(() => setCopyState("idle"), 1200);
  };

  return (
    <div className="detail-panel">
      <div className="detail-heading">
        <div>
          <div className="eyebrow">SPAN DETAIL</div>
          <h3>{span.name}</h3>
          <span className="mono muted">{span.id}</span>
        </div>
        <div className="detail-actions">
          <IconButton label={copyState === "copied" ? "Span ID copied" : "Copy span ID"} onClick={() => void handleCopySpanId()}>
            <Copy size={15} />
          </IconButton>
        </div>
      </div>

      <div className="detail-status">
        <StatusBadge status={span.status} />
        <button type="button" className="trace-link" onClick={onViewTrace}>
          Trace {span.trace_id} <ExternalLink size={12} />
        </button>
      </div>

      <div className="detail-grid">
        <div>
          <label>Agent</label>
          <strong>{span.agent_name}</strong>
        </div>
        <div>
          <label>Input tokens</label>
          <strong>{span.input_tokens != null ? formatNumber(span.input_tokens) : "-"}</strong>
        </div>
        <div>
          <label>Output tokens</label>
          <strong>{span.output_tokens != null ? formatNumber(span.output_tokens) : "-"}</strong>
        </div>
        <div>
          <label>Total tokens</label>
          <strong>{span.token_count != null ? formatNumber(span.token_count) : "-"}</strong>
        </div>
      </div>

      <div className="detail-code-stack">
        <CodeBlockField label="Input data" value={span.input} />
        <CodeBlockField label="Output data" value={span.output} />
        <CodeBlockField label="Error" value={span.error} />
        <CodeBlockField label="Reasoning" value={span.reasoning} />
        <CodeBlockField label="Tool calls" value={span.tool_calls} />
        <CodeBlockField label="Stop reason" value={span.stop_reason} />
        <CodeBlockField label="Metadata" value={span.metadata} />
      </div>

      <div className="detail-footer">
        <button type="button" className="secondary-button" onClick={onViewTrace}>
          <GitBranch size={14} /> View full trace
        </button>
        <button type="button" className="secondary-button" onClick={() => downloadJson(`${span.id}.json`, span)}>
          <Download size={14} /> Export
        </button>
      </div>
    </div>
  );
}

export function LogsView({
  onDashboard,
  spans,
  setSpans,
  selectedId,
  setSelectedId,
  search,
  setSearch,
}: {
  onDashboard: () => void;
  spans: Span[];
  setSpans: React.Dispatch<React.SetStateAction<Span[]>>;
  selectedId: string;
  setSelectedId: (value: string) => void;
  search: string;
  setSearch: (value: string) => void;
}) {
  const [type, setType] = useState("");
  const [range, setRange] = useState("Last 24 hours");
  const [total, setTotal] = useState(0);
  const [traceCount, setTraceCount] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);

  const selectedRef = useRef(selectedId);
  selectedRef.current = selectedId;

  const fetchLogs = useCallback(
    async (offset = 0) => {
      setLoading(true);
      setError("");

      const params = new URLSearchParams({
        search,
        period: periodValues[range],
        limit: "100",
        offset: String(offset),
      });
      if (type) params.set("event_type", type);

      try {
        const response = await fetch(`/api/logs?${params}`);
        const payload = await response.json();
        if (!response.ok) throw new Error(apiError(payload, "Could not load logs."));

        const data = payload as LogsResponse;
        const orderedItems = orderSpansForWaterfall(data.items);
        setSpans((current) => orderSpansForWaterfall(offset ? [...current, ...orderedItems] : orderedItems));
        setTotal(data.total);
        setTraceCount(data.trace_count);
        setHasMore(data.has_more);

        if (!offset && !orderedItems.some((span) => span.id === selectedRef.current)) {
          setSelectedId(orderedItems[0]?.id ?? "");
        }
      } catch (cause) {
        if (!(cause instanceof DOMException && cause.name === "AbortError")) {
          setError(cause instanceof Error ? cause.message : "Could not load logs.");
        }
        if (!offset) setSpans([]);
      } finally {
        setLoading(false);
      }
    },
    [range, reload, search, setSelectedId, setSpans, type],
  );

  useEffect(() => {
    const timer = window.setTimeout(() => void fetchLogs(), 250);
    return () => window.clearTimeout(timer);
  }, [fetchLogs]);

  const selected = spans.find((span) => span.id === selectedId);

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">INVESTIGATE</div>
          <h1>Logs</h1>
          <p>Inspect agent activity stored by the connected backend.</p>
        </div>
        <div className="heading-actions">
          <ExportMenu rows={spans.map((span) => ({ ...span }))} baseName="auditagent-logs" label="Export loaded logs" />
          <button type="button" className="primary-button" onClick={onDashboard}>
            <BarChart3 size={14} /> View dashboard
          </button>
        </div>
      </div>

      <FilterBar
        search={search}
        setSearch={setSearch}
        type={type}
        setType={setType}
        range={range}
        setRange={setRange}
        onRefresh={() => setReload((value) => value + 1)}
        refreshing={loading}
      />

      {error && (
        <div className="api-error">
          <AlertCircle size={15} />
          {error}
        </div>
      )}

      <div className="logs-layout">
        <section className="explorer-card">
          <div className="explorer-toolbar">
            <div>
              <strong>Trace waterfall</strong>
              <span>
                {formatNumber(total)} spans · {formatNumber(traceCount)} traces
              </span>
            </div>
            <div className="toolbar-actions">
              <span className="live-source">
                <span className="green-dot" /> Database
              </span>
            </div>
          </div>

          <div className="waterfall-scroll">
            <div className="table-head">
              <span>TIMESTAMP (UTC)</span>
              <span>SPAN</span>
              <span>SPAN TYPE</span>
              <span>MODEL</span>
              <span>DURATION</span>
              <span>COST</span>
              <span>STATUS</span>
            </div>
            <div className="span-list">
              {loading && !spans.length ? (
                <div className="no-results">
                  <RefreshCw size={20} className="spin" />
                  <strong>Loading backend logs</strong>
                </div>
              ) : spans.length ? (
                spans.map((span) => (
                  <SpanRow
                    key={span.id}
                    span={span}
                    selected={selectedId === span.id}
                    onSelect={() => setSelectedId(span.id)}
                  />
                ))
              ) : (
                <div className="no-results">
                  <Search size={20} />
                  <strong>No spans found</strong>
                  <span>The backend returned no matching records.</span>
                </div>
              )}
            </div>
          </div>

          <div className="list-footer">
            <span>
              Showing {formatNumber(spans.length)} of {formatNumber(total)} spans
            </span>
            {hasMore && (
              <button type="button" onClick={() => void fetchLogs(spans.length)} disabled={loading}>
                Load more <ArrowDown size={13} />
              </button>
            )}
          </div>
        </section>

        <section className="detail-card">
          <DetailPanel span={selected} onViewTrace={() => selected && setSearch(selected.trace_id)} />
        </section>
      </div>
    </>
  );
}
