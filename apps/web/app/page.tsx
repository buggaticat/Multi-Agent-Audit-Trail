"use client";



import {
  Activity, AlertCircle, ArrowDown, ArrowUpRight, BarChart3, Bot, ChevronDown,
  ChevronRight, Clock3, Copy, Database, Download, ExternalLink, Filter, GitBranch,
  Layers3, LayoutDashboard, PanelLeftClose, PanelLeftOpen, PencilLine, RefreshCw,
  RotateCcw, Search, Send, ShieldCheck, Sparkles, Square, Timer, TriangleAlert, X, Zap,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { createPortal } from "react-dom";

import ReactMarkdown from "react-markdown";

import remarkGfm from "remark-gfm";



type Page = "logs" | "dashboard";

type SpanStatus = "success" | "error" | "running";

type Span = {

  id: string; trace_id: string; parent_span_id: string | null; depth: number; name: string;

  event_type: string; agent_name: string; model: string | null; started_at: string | null;

  duration_ms: number | null; cost_usd: number | null; status: SpanStatus;

  input: unknown; output: unknown; tool_calls: unknown[];

  input_tokens: number | null; output_tokens: number | null; token_count: number | null;

  stop_reason: string | null; reasoning: string | null; summary: string; error: Record<string, unknown> | null;

  metadata: Record<string, unknown>;

};

type LogsResponse = { items: Span[]; total: number; trace_count: number; has_more: boolean; generated_at: string };

type DashboardData = {

  period: string; generated_at: string;

  kpis: { total_traces: number; success_rate: number; total_cost_usd: number; root_p95_duration_ms: number; deltas: Record<string, number | null> };

  activity: { bucket: string; traces: number; errors: number }[];

  cost_by_model: { model: string; cost_usd: number }[];

  cost_analytics: {

    "1h": CostAnalyticsWindow;

    "1d": CostAnalyticsWindow;

    "1m": CostAnalyticsWindow;

  };

  trace_analytics: {

    "1h": TraceAnalyticsWindow;

    "1d": TraceAnalyticsWindow;

    "1m": TraceAnalyticsWindow;

  };

  llm_analytics: {

    "1h": LlmAnalyticsWindow;

    "1d": LlmAnalyticsWindow;

    "1m": LlmAnalyticsWindow;

  };

  tool_analytics: {

    "1h": ToolAnalyticsWindow;

    "1d": ToolAnalyticsWindow;

    "1m": ToolAnalyticsWindow;

  };

  reliability: { success: number; error: number; running: number };

  token_analytics: {

    "1h": TokenAnalyticsWindow;

    "1d": TokenAnalyticsWindow;

    "1m": TokenAnalyticsWindow;

  };

  agents: { name: string; traces: number; error_rate: number; p95_duration_ms: number }[];

};

type ChatChart = {

  title?: string;

  row_count?: number;

  sql?: string;

  figure?: {

    data?: Array<Record<string, unknown>>;

    layout?: { title?: { text?: string } | string } & Record<string, unknown>;

  };

};

type ChatLogPanel = {

  title?: string;

  row_count?: number;

  sql?: string;

  rows?: Record<string, unknown>[];

};

const CHAT_ASSISTANT_GREETING = "Ask me to investigate traces, errors, latency, or spend in your connected project.";


const typeLabels: Record<string, string> = { llm: "LLM", tool: "Tool", function: "Function", task: "Task", reasoning: "Reason", compaction: "Compact" };

const typeClass: Record<string, string> = { llm: "blue", tool: "purple", function: "purple", task: "green", reasoning: "yellow", compaction: "yellow" };

const periodValues: Record<string, string> = { "Last 1 hour": "1h", "Last 24 hours": "24h", "Last 7 days": "7d", "Last 30 days": "30d", "All time": "all" };

const tokenRangeLabels: Record<TokenRange, string> = { "1h": "1h", "1d": "1d", "1m": "1m" };

const EMPTY_TOKEN_WINDOW: TokenAnalyticsWindow = {
  summary: { input_tokens: 0, output_tokens: 0, total_tokens: 0 },
  series: [],
};

const EMPTY_TOKEN_ANALYTICS: DashboardData["token_analytics"] = {
  "1h": EMPTY_TOKEN_WINDOW,
  "1d": EMPTY_TOKEN_WINDOW,
  "1m": EMPTY_TOKEN_WINDOW,
};

const EMPTY_COST_WINDOW: CostAnalyticsWindow = {
  summary: { cost_usd: 0 },
  series: [],
};

const EMPTY_COST_ANALYTICS: DashboardData["cost_analytics"] = {
  "1h": EMPTY_COST_WINDOW,
  "1d": EMPTY_COST_WINDOW,
  "1m": EMPTY_COST_WINDOW,
};

const EMPTY_TRACE_WINDOW: TraceAnalyticsWindow = {
  series: [],
};

const EMPTY_TRACE_ANALYTICS: DashboardData["trace_analytics"] = {
  "1h": EMPTY_TRACE_WINDOW,
  "1d": EMPTY_TRACE_WINDOW,
  "1m": EMPTY_TRACE_WINDOW,
};

const EMPTY_LLM_WINDOW: LlmAnalyticsWindow = {
  summary: { call_count: 0, avg_latency_ms: 0 },
  series: [],
};

const EMPTY_LLM_ANALYTICS: DashboardData["llm_analytics"] = {
  "1h": EMPTY_LLM_WINDOW,
  "1d": EMPTY_LLM_WINDOW,
  "1m": EMPTY_LLM_WINDOW,
};

const EMPTY_TOOL_WINDOW: ToolAnalyticsWindow = {
  series: [],
};

const EMPTY_TOOL_ANALYTICS: DashboardData["tool_analytics"] = {
  "1h": EMPTY_TOOL_WINDOW,
  "1d": EMPTY_TOOL_WINDOW,
  "1m": EMPTY_TOOL_WINDOW,
};


type TokenRange = "1h" | "1d" | "1m";

type TokenAnalyticsWindow = {

  summary: { input_tokens: number; output_tokens: number; total_tokens: number };

  series: { bucket: string; input_tokens: number; output_tokens: number; total_tokens: number }[];

};

type CostAnalyticsWindow = {

  summary: { cost_usd: number };

  series: { bucket: string; cost_usd: number }[];

};

type TraceAnalyticsWindow = {

  series: {

    bucket: string;

    trace_count: number;

    avg_latency_ms: number;

    error_rate: number;

  }[];

};

type LlmAnalyticsWindow = {

  summary: { call_count: number; avg_latency_ms: number };

  series: { bucket: string; call_count: number; avg_latency_ms: number }[];

};

type ToolAnalyticsWindow = {

  series: { tool_name: string; run_count: number; error_rate: number; avg_latency_ms: number }[];

};



function apiError(payload: unknown, fallback: string): string {

  return payload && typeof payload === "object" && "detail" in payload ? String((payload as { detail: unknown }).detail) : fallback;

}

function formatCost(value: number | null) { return value == null ? "—" : `$${value.toFixed(5)}`; }

function formatDuration(value: number | null) { return value == null ? "—" : value >= 1000 ? `${(value / 1000).toFixed(2)}s` : `${Math.round(value)}ms`; }

function formatNumber(value: number) { return new Intl.NumberFormat().format(value); }

function formatDelta(value: number | null | undefined) { return value == null ? "No prior data" : `${value >= 0 ? "+" : ""}${value.toFixed(1)}%`; }

type TimestampParts = { date: string; time: string };

function findLastIndex<T>(items: T[], predicate: (item: T, index: number) => boolean) {
  for (let index = items.length - 1; index >= 0; index -= 1) {
    if (predicate(items[index], index)) return index;
  }
  return -1;
}


async function copyTextToClipboard(text: string) {

  try {

    if (navigator.clipboard?.writeText) {

      await navigator.clipboard.writeText(text);

      return true;

    }

  } catch {

    // Fall through to the legacy path below.

  }



  try {

    const textarea = document.createElement("textarea");

    textarea.value = text;

    textarea.readOnly = true;

    textarea.style.position = "fixed";

    textarea.style.opacity = "0";

    document.body.appendChild(textarea);

    textarea.select();

    textarea.setSelectionRange(0, text.length);

    const copied = document.execCommand("copy");

    document.body.removeChild(textarea);

    return copied;

  } catch {

    return false;

  }

}



function formatUtcTimestamp(value: string | null): TimestampParts | null {

  if (!value) return null;

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) return null;

  const pad = (input: number) => String(input).padStart(2, "0");

  return {

    date: `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())}`,

    time: `${pad(date.getUTCHours())}:${pad(date.getUTCMinutes())}:${pad(date.getUTCSeconds())}`,

  };

}



function TimestampDisplay({ value }: { value: string | null }) {

  const parts = formatUtcTimestamp(value);

  if (!parts) return <span className="timestamp-empty">â€”</span>;

  return <span className="timestamp-display" title={`${parts.date} ${parts.time} UTC`}><span className="timestamp-date">{parts.date}</span><span className="timestamp-time">{parts.time}</span></span>;

}

function compareSpansOldestFirst(left: Span, right: Span) {

    const leftTime = left.started_at ? Date.parse(left.started_at) : Number.POSITIVE_INFINITY;

    const rightTime = right.started_at ? Date.parse(right.started_at) : Number.POSITIVE_INFINITY;

    return leftTime - rightTime || left.id.localeCompare(right.id);

}

function orderSpansForWaterfall(spans: Span[]) {

  const byId = new Map(spans.map((span) => [span.id, span]));

  const children = new Map<string, Span[]>();

  const roots: Span[] = [];



  for (const span of spans) {

    if (span.parent_span_id && byId.has(span.parent_span_id)) {

      const siblings = children.get(span.parent_span_id) ?? [];

      siblings.push(span);

      children.set(span.parent_span_id, siblings);

    } else {

      roots.push(span);

    }

  }



  roots.sort(compareSpansOldestFirst);

  for (const siblings of children.values()) siblings.sort(compareSpansOldestFirst);



  const ordered: Span[] = [];

  const visited = new Set<string>();

  const appendTree = (span: Span) => {

    if (visited.has(span.id)) return;

    visited.add(span.id);

    ordered.push(span);

    for (const child of children.get(span.id) ?? []) appendTree(child);

  };

  for (const root of roots) appendTree(root);

  // Preserve malformed/cyclic records without allowing them to break the list.

  for (const span of [...spans].sort(compareSpansOldestFirst)) appendTree(span);

  return ordered;

}

function downloadJson(name: string, value: unknown) {

  const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], { type: "application/json" }));

  const link = document.createElement("a"); link.href = url; link.download = name; link.click(); URL.revokeObjectURL(url);

}



type ExportFormat = "json" | "csv" | "sqlite";

type SaveFilePickerOptions = {

  suggestedName?: string;

  types?: Array<{ description?: string; accept: Record<string, string[]> }>;

};

type SaveFileHandle = {

  createWritable: () => Promise<{ write: (blob: Blob) => Promise<void>; close: () => Promise<void> }>;

};



function encodeCsvValue(value: unknown) {

  const text = value == null ? "" : typeof value === "string" ? value : JSON.stringify(value);

  return /[",\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;

}



function rowsToCsv(rows: Record<string, unknown>[]) {

  const columns = rows.length ? Object.keys(rows[0]) : [];

  const header = columns.join(",");

  const body = rows.map((row) => columns.map((column) => encodeCsvValue(row[column])).join(",")).join("\r\n");

  return [header, body].filter(Boolean).join("\r\n");

}



function requestSaveHandle(suggestedName: string, mimeType: string) {

  const picker = (window as Window & {

    showSaveFilePicker?: (options?: SaveFilePickerOptions) => Promise<SaveFileHandle>;

  }).showSaveFilePicker;

  if (!picker) return null;

  const extension = suggestedName.slice(suggestedName.lastIndexOf("."));

  // Calling the picker before any await preserves the click's transient user activation.

  return picker.call(window, {

    suggestedName,

    types: [{ description: "Export file", accept: { [mimeType]: [extension] } }],

  });

}



async function saveBlob(blob: Blob, suggestedName: string, handlePromise: Promise<SaveFileHandle> | null) {

  if (handlePromise) {

    const handle = await handlePromise;

    const writable = await handle.createWritable();

    await writable.write(blob);

    await writable.close();

    return;

  }

  throw new Error("This browser does not support choosing a save location. Please use Chrome or Edge over HTTPS or localhost.");

}



async function exportRows(rows: Record<string, unknown>[], format: ExportFormat, baseName: string) {

  if (!rows.length) return;

  const extension = format === "sqlite" ? "sqlite" : format;

  const mimeType = format === "json" ? "application/json" : format === "csv" ? "text/csv" : "application/x-sqlite3";

  const suggestedName = `${baseName}.${extension}`;

  const handlePromise = requestSaveHandle(suggestedName, mimeType);

  if (format === "sqlite") {

    // Let the user choose the destination before waiting for server-side generation.

    const handle = handlePromise ? await handlePromise : null;

    const response = await fetch("/api/logs/export", {

      method: "POST",

      headers: { "content-type": "application/json" },

      body: JSON.stringify({ format, rows }),

    });

    if (!response.ok) throw new Error("Could not create the SQLite export.");

    await saveBlob(await response.blob(), suggestedName, handle ? Promise.resolve(handle) : null);

    return;

  }

  const blob = new Blob([format === "csv" ? rowsToCsv(rows) : JSON.stringify(rows, null, 2)], { type: format === "csv" ? "text/csv" : "application/json" });

  await saveBlob(blob, suggestedName, handlePromise);

}



function ExportMenu({ rows, baseName, label = "Download", compact = false }: { rows: Record<string, unknown>[]; baseName: string; label?: string; compact?: boolean }) {

  const [open, setOpen] = useState(false);

  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {

    if (!open) return;

    const closeMenu = (event: MouseEvent) => {

      if (!menuRef.current?.contains(event.target as Node)) setOpen(false);

    };

    document.addEventListener("mousedown", closeMenu);

    return () => document.removeEventListener("mousedown", closeMenu);

  }, [open]);

  const runExport = async (format: ExportFormat) => {

    setOpen(false);

    try {

      await exportRows(rows, format, baseName);

    } catch (error) {

      if (error instanceof DOMException && error.name === "AbortError") return;

      window.alert(error instanceof Error ? error.message : "Could not export the logs.");

    }

  };

  return <div className={`export-menu${compact ? " compact" : ""}`} ref={menuRef}>

    <button className={compact ? "export-menu-trigger" : "secondary-button export-menu-trigger"} onClick={() => setOpen((value) => !value)} disabled={!rows.length} aria-haspopup="menu" aria-expanded={open}>

      <Download size={compact ? 13 : 14} /> {label} <ChevronDown size={compact ? 11 : 13} />

    </button>

    {open && <div className="export-menu-popover" role="menu">

      <button onClick={() => void runExport("json")}>JSON</button>

      <button onClick={() => void runExport("csv")}>CSV</button>

      <button onClick={() => void runExport("sqlite")}>SQLite</button>

    </div>}

  </div>;

}



function humanizeKey(key: string) {

  return key.replaceAll("_", " ").replace(/([a-z])([A-Z])/g, "$1 $2").replace(/^./, (char) => char.toUpperCase());

}



function formatCell(value: unknown) {

  if (value == null) return "—";

  if (typeof value === "number") return Number.isFinite(value) ? value.toLocaleString() : String(value);

  if (typeof value === "boolean") return value ? "true" : "false";

  if (typeof value === "string") return value;

  return JSON.stringify(value);

}



function IconButton({ label, children, onClick, disabled = false }: { label: string; children: React.ReactNode; onClick?: () => void; disabled?: boolean }) {

  return <button className="icon-button" aria-label={label} title={label} onClick={onClick} disabled={disabled}>{children}</button>;

}



function AppSidebar({ page, setPage, collapsed, setCollapsed }: { page: Page; setPage: (page: Page) => void; collapsed: boolean; setCollapsed: (value: boolean) => void }) {

  return <aside className={`sidebar ${collapsed ? "collapsed" : ""}`}>

    <div className="brand"><div className="brand-mark"><Activity size={17} /></div>{!collapsed && <span>audit<span className="brand-accent">agent</span></span>}</div>

    <div className="side-label">{!collapsed && "NAVIGATE"}</div>

    <nav className="side-nav" aria-label="Primary navigation">

      <button className={`nav-item ${page === "logs" ? "active" : ""}`} onClick={() => setPage("logs")}><Layers3 size={17} /><span>Logs</span>{page === "logs" && <span className="active-pill" />}</button>

      <button className={`nav-item ${page === "dashboard" ? "active" : ""}`} onClick={() => setPage("dashboard")}><LayoutDashboard size={17} /><span>Dashboard</span>{page === "dashboard" && <span className="active-pill" />}</button>

    </nav>

    <div className="sidebar-bottom" />

    <IconButton label={collapsed ? "Expand sidebar" : "Collapse sidebar"} onClick={() => setCollapsed(!collapsed)}>{collapsed ? <PanelLeftOpen size={17} /> : <PanelLeftClose size={17} />}</IconButton>

  </aside>;

}



function Topbar({ page, connected }: { page: Page; connected: boolean | null }) {

  return <header className="topbar"><div className="breadcrumbs"><span className="crumb-muted">AuditAgent</span><span className="slash">/</span><span>{page === "logs" ? "Logs" : "Dashboard"}</span></div><div className="top-actions"><div className={`status-dot ${connected === false ? "offline" : ""}`}><span />{connected === null ? "Connecting…" : connected ? "Backend connected" : "Backend offline"}</div></div></header>;

}



function StatusBadge({ status }: { status: SpanStatus }) {

  return <span className={`status ${status}`}><span className="status-dot-small" />{status[0].toUpperCase() + status.slice(1)}</span>;

}



function SpanIcon({ type }: { type: string }) {

  return type === "llm" ? <Sparkles size={12} /> : type === "tool" || type === "function" ? <Zap size={12} /> : type === "task" ? <GitBranch size={12} /> : <Bot size={12} />;

}



function SpanRow({ span, selected, onSelect }: { span: Span; selected: boolean; onSelect: () => void }) {

  const color = typeClass[span.event_type] ?? "yellow";

  return <button className={`span-row ${selected ? "selected" : ""}`} onClick={onSelect}>

    <div className="row-timestamp"><TimestampDisplay value={span.started_at} /></div>

    <div className="row-main" style={{ paddingLeft: `${span.depth * 22}px` }}><span className={`tree-line ${span.depth > 0 ? "child" : ""}`} />{span.depth > 0 ? <ChevronRight size={13} className="row-chevron" /> : <span className="trace-chevron"><ChevronDown size={13} /></span>}<span className={`type-icon ${color}`}><SpanIcon type={span.event_type} /></span><span className="row-name">{span.name}</span>{span.status === "error" && <TriangleAlert size={13} className="error-icon" />}</div>

    <div className="row-type"><span className={`type-label ${color}`}>{typeLabels[span.event_type] ?? span.event_type}</span></div><div className="row-model">{span.model ?? "—"}</div><div className="row-duration">{formatDuration(span.duration_ms)}</div><div className="row-cost">{formatCost(span.cost_usd)}</div><div className="row-status"><StatusBadge status={span.status} /></div>

  </button>;

}



function DetailPanel({ span, onViewTrace }: { span?: Span; onViewTrace: () => void }) {

  const [copyState, setCopyState] = useState<"idle" | "copied">("idle");

  const [tab, setTab] = useState<"overview" | "metadata">("overview");

  useEffect(() => {

    setCopyState("idle");

  }, [span?.id]);

  useEffect(() => {

    setTab("overview");

  }, [span?.id]);

  if (!span) return <div className="detail-empty"><div className="empty-icon"><Layers3 size={20} /></div><strong>Select a span to inspect</strong><span>Choose a database-backed log row to see its details.</span></div>;

  const handleCopySpanId = async () => {

    const copied = await copyTextToClipboard(span.id);

    if (!copied) {

      window.alert("Could not copy the span ID.");

      return;

    }

    setCopyState("copied");

    window.setTimeout(() => setCopyState("idle"), 1200);

  };

  return <div className="detail-panel">

    <div className="detail-heading"><div><div className="eyebrow">SPAN DETAIL</div><h3>{span.name}</h3><span className="mono muted">{span.id}</span></div><div className="detail-actions"><IconButton label={copyState === "copied" ? "Span ID copied" : "Copy span ID"} onClick={() => void handleCopySpanId()}><Copy size={15} /></IconButton></div></div>

    <div className="detail-status"><StatusBadge status={span.status} /><button className="trace-link" onClick={onViewTrace}>Trace {span.trace_id} <ExternalLink size={12} /></button></div>

    <div className="detail-grid"><div><label>Agent</label><strong>{span.agent_name}</strong></div><div><label>Input tokens</label><strong>{span.input_tokens != null ? formatNumber(span.input_tokens) : "-"}</strong></div><div><label>Output tokens</label><strong>{span.output_tokens != null ? formatNumber(span.output_tokens) : "-"}</strong></div><div><label>Total tokens</label><strong>{span.token_count != null ? formatNumber(span.token_count) : "-"}</strong></div></div>

    <div className="detail-tabs"><button className={tab === "overview" ? "active" : ""} onClick={() => setTab("overview")}>Overview</button><button className={tab === "metadata" ? "active" : ""} onClick={() => setTab("metadata")}>Metadata</button></div>

    {tab === "overview" ? <div className="detail-description"><label>Summary</label><p>{span.summary}</p></div> : <pre className="detail-code-view">{JSON.stringify(span.metadata, null, 2)}</pre>}

    <div className="detail-footer"><button className="secondary-button" onClick={onViewTrace}><GitBranch size={14} /> View full trace</button><button className="secondary-button" onClick={() => downloadJson(`${span.id}.json`, span)}><Download size={14} /> Export</button></div>

  </div>;

}



function ChartCard({ chart }: { chart: ChatChart }) {

  const figure = chart.figure;

  const trace = figure?.data?.[0];

  const traceType = String(trace?.type ?? "bar");

  const layoutTitle = figure?.layout?.title;

  const title = chart.title ?? (typeof layoutTitle === "string" ? layoutTitle : layoutTitle?.text) ?? "Chart";



  if (!trace) return null;



  if (traceType === "pie") {

    const labels = Array.isArray(trace.labels) ? trace.labels.map(String) : [];

    const values = Array.isArray(trace.values) ? trace.values.map((value) => Number(value) || 0) : [];

    const total = Math.max(1, values.reduce((sum, value) => sum + value, 0));

    let start = 0;

    const segments = values.map((value, index) => {

      const end = start + value / total * 100;

      const color = ["#7d8cff", "#ee9a65", "#55c9a5", "#a58bfa", "#f2b183"][index % 5];

      const segment = `${color} ${start}% ${end}%`;

      start = end;

      return segment;

    });

    return <div className="chat-attachment"><strong>{title}</strong><div className="mini-pie-wrap"><div className="mini-pie" style={{ background: `conic-gradient(${segments.join(", ")})` }}><span>{values.length}</span></div><div className="mini-pie-legend">{labels.map((label, index) => <span key={`${label}-${index}`}><i style={{ background: ["#7d8cff", "#ee9a65", "#55c9a5", "#a58bfa", "#f2b183"][index % 5] }} />{label}</span>)}</div></div></div>;

  }



  const xValues = Array.isArray(trace.x) ? trace.x.map(String) : [];

  const yValues = Array.isArray(trace.y) ? trace.y.map((value) => Number(value) || 0) : [];

  const max = Math.max(1, ...yValues);

  if (!xValues.length || !yValues.length) return null;



  if (traceType === "line" || traceType === "scatter") {

    const width = 640;

    const height = 180;

    const points = yValues.map((value, index) => {

      const x = xValues.length < 2 ? width / 2 : index * (width - 24) / (xValues.length - 1) + 12;

      const y = height - 14 - value / max * (height - 30);

      return `${x},${y}`;

    }).join(" ");

    return <div className="chat-attachment"><strong>{title}</strong><div className="mini-chart"><svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none"><polyline points={points} fill="none" stroke="#8290ff" strokeWidth="2.5" /></svg></div></div>;

  }



  return <div className="chat-attachment"><strong>{title}</strong><div className="mini-bars">{xValues.map((label, index) => <div className="mini-bar-row" key={`${label}-${index}`}><div className="bar-label"><span>{label}</span><strong>{formatCell(yValues[index])}</strong></div><div className="bar-track"><i style={{ width: `${yValues[index] / max * 100}%`, background: ["#7d8cff", "#a58bfa", "#ee9a65", "#55c9a5"][index % 4] }} /></div></div>)}</div></div>;

}



function LogPanelCard({ panel }: { panel: ChatLogPanel }) {

  const rows = panel.rows ?? [];

  const columns = rows.length ? Object.keys(rows[0]) : [];

  const title = panel.title ?? "Logs";

  return <div className="chat-attachment"><div className="chat-attachment-head"><strong>{title}</strong><span>{panel.row_count ?? rows.length} rows</span></div>{panel.sql && <pre className="chat-sql">{panel.sql}</pre>}{rows.length ? <div className="chat-log-table-wrap"><table className="chat-log-table"><thead><tr>{columns.map((column) => <th key={column}>{humanizeKey(column)}</th>)}</tr></thead><tbody>{rows.map((row, rowIndex) => <tr key={rowIndex}>{columns.map((column) => <td key={column}>{formatCell(row[column])}</td>)}</tr>)}</tbody></table></div> : <div className="chart-empty">No log rows were returned.</div>}<ExportMenu rows={rows} baseName="auditagent-fetched-logs" /></div>;

}



function LogPanelModal({ panel, onClose }: { panel: ChatLogPanel; onClose: () => void }) {
  useEffect(() => {
    const closeOnEscape = (event: KeyboardEvent) => { if (event.key === "Escape") onClose(); };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [onClose]);

  return createPortal(<div className="log-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>

    <section className="log-modal" role="dialog" aria-modal="true" aria-label={panel.title ?? "Fetched logs"}>
      <div className="log-modal-header"><div><span className="eyebrow">FETCHED LOGS</span><h2>{panel.title ?? "Logs"}</h2></div><IconButton label="Close fetched logs" onClick={onClose}><X size={17} /></IconButton></div>
      <LogPanelCard panel={panel} />
    </section>
  </div>, document.body);

}



function LogFileCard({ panel, onView }: { panel: ChatLogPanel; onView: () => void }) {
  const rows = panel.rows ?? [];
  return <div className="log-file-card"><div className="log-file-icon"><Database size={18} /></div><div className="log-file-info"><strong>{panel.title ?? "Fetched logs"}</strong><span>3 formats · {panel.row_count ?? rows.length} rows</span></div><div className="log-file-actions"><button onClick={onView} disabled={!rows.length}><ExternalLink size={13} /> View</button><ExportMenu rows={rows} baseName="auditagent-fetched-logs" compact /></div></div>;
}



function MarkdownMessage({ text }: { text: string }) {
  return <div className="message-markdown"><ReactMarkdown remarkPlugins={[remarkGfm]}>{text}</ReactMarkdown></div>;
}



type TraceMessage = {
  id: string;
  role: "assistant" | "user";
  text: string;
  checkpointId?: string;
  forkFromCheckpointId?: string | null;
  citations?: string[];
  traceId?: string;
  chart?: ChatChart | null;
  logPanel?: ChatLogPanel | null;
};

const CHAT_GREET_MESSAGE: TraceMessage = {
  id: "greeting",
  role: "assistant",
  text: CHAT_ASSISTANT_GREETING,
};

type ChatHistoryMessage = {
  id: string;
  role: "assistant" | "user";
  text: string;
  checkpoint_id: string;
  fork_from_checkpoint_id?: string | null;
  citations?: string[];
  chart?: ChatChart | null;
  log_panel?: ChatLogPanel | null;
};

type ChatHistoryResponse = {
  thread_id: string;
  current_checkpoint_id: string | null;
  messages: ChatHistoryMessage[];
};

function TraceChatPanel({
  onOpenTrace,
  width,
  collapsed,
  onToggleCollapsed,
  onResizeStart,
}: {
  onOpenTrace: (traceId: string) => void;
  width: number;
  collapsed: boolean;
  onToggleCollapsed: () => void;
  onResizeStart: (event: React.PointerEvent<HTMLDivElement>) => void;
}) {
  const [messages, setMessages] = useState<TraceMessage[]>([CHAT_GREET_MESSAGE]);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [openLogs, setOpenLogs] = useState<ChatLogPanel | null>(null);
  const [editingMessageId, setEditingMessageId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState("");
  const [copiedMessageId, setCopiedMessageId] = useState<string | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const editTextareaRef = useRef<HTMLTextAreaElement>(null);
  const threadId = useRef(typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `thread-${Date.now()}`);
  const messageSeq = useRef(0);
  const requestSeq = useRef(0);
  const activeRequest = useRef<AbortController | null>(null);
  const copyTimer = useRef<number | null>(null);

  const makeMessageId = () => `local-${++messageSeq.current}`;

  const mapHistoryMessage = (message: ChatHistoryMessage): TraceMessage => ({
    id: message.id,
    role: message.role,
    text: message.text,
    checkpointId: message.checkpoint_id,
    forkFromCheckpointId: message.fork_from_checkpoint_id ?? null,
    citations: message.citations,
    traceId: undefined,
    chart: message.role === "assistant" ? message.chart ?? null : null,
    logPanel: message.role === "assistant" ? message.log_panel ?? null : null,
  });

  const loadHistory = useCallback(async (preserveTraceId?: string) => {
    const response = await fetch(`/api/chat?thread_id=${encodeURIComponent(threadId.current)}`);
    const raw = await response.text();
    let payload: ChatHistoryResponse;
    try {
      payload = raw ? JSON.parse(raw) : { thread_id: threadId.current, current_checkpoint_id: null, messages: [] };
    } catch {
      throw new Error(response.ok ? "The chat history returned an invalid response." : `Chat history failed (${response.status}).`);
    }
    if (!response.ok) throw new Error(apiError(payload, "Could not load the chat history."));
    const nextMessages = payload.messages.map(mapHistoryMessage);
    if (preserveTraceId && nextMessages.length) {
      for (let index = nextMessages.length - 1; index >= 0; index -= 1) {
        if (nextMessages[index]?.role === "assistant") {
          nextMessages[index] = { ...nextMessages[index], traceId: preserveTraceId };
          break;
        }
      }
    }
    setMessages(nextMessages.length ? [CHAT_GREET_MESSAGE, ...nextMessages] : [CHAT_GREET_MESSAGE]);
    messageSeq.current = 0;
  }, []);
  useEffect(() => () => {
    if (copyTimer.current != null) window.clearTimeout(copyTimer.current);
    activeRequest.current?.abort();
  }, []);

  useEffect(() => {
    const textarea = textareaRef.current;
    if (!textarea) return;
    const maxHeight = 140;
    textarea.style.height = "auto";
    const nextHeight = Math.min(textarea.scrollHeight, maxHeight);
    textarea.style.height = `${nextHeight}px`;
    textarea.style.overflowY = textarea.scrollHeight > maxHeight ? "auto" : "hidden";
  }, [draft]);

  useEffect(() => {
    const textarea = editTextareaRef.current;
    if (!textarea) return;
    const maxHeight = 140;
    textarea.style.height = "auto";
    const nextHeight = Math.min(textarea.scrollHeight, maxHeight);
    textarea.style.height = `${nextHeight}px`;
    textarea.style.overflowY = textarea.scrollHeight > maxHeight ? "auto" : "hidden";
  }, [editDraft, editingMessageId]);

  useEffect(() => {
    if (!editingMessageId) return;
    const frame = window.requestAnimationFrame(() => {
      const textarea = editTextareaRef.current;
      textarea?.focus();
      if (textarea) textarea.setSelectionRange(textarea.value.length, textarea.value.length);
    });
    return () => window.cancelAnimationFrame(frame);
  }, [editingMessageId]);

  const stopGeneration = () => {
    requestSeq.current += 1;
    activeRequest.current?.abort();
    activeRequest.current = null;
    setSending(false);
  };

  const copyMessage = async (message: TraceMessage) => {
    const copied = await copyTextToClipboard(message.text);
    if (!copied) {
      window.alert("Could not copy the message text.");
      return;
    }
    setCopiedMessageId(message.id);
    if (copyTimer.current != null) window.clearTimeout(copyTimer.current);
    copyTimer.current = window.setTimeout(() => setCopiedMessageId((current) => (current === message.id ? null : current)), 1200);
  };

  const retryMessage = async (assistantMessage: TraceMessage) => {
    if (sending || assistantMessage.role !== "assistant") return;
    const assistantIndex = messages.findIndex((message) => message.id === assistantMessage.id);
    if (assistantIndex < 0) return;
    const priorUserIndex = findLastIndex(messages.slice(0, assistantIndex), (message) => message.role === "user");
    if (priorUserIndex < 0) return;
    const priorUserMessage = messages[priorUserIndex];
    if (!priorUserMessage) return;
    await submitMessage(priorUserMessage.text, priorUserMessage.id);
  };

  const submitMessage = async (rawText: string, replaceMessageId?: string) => {
    const text = rawText.trim();
    if (!text) return;
    if (sending && !replaceMessageId) return;

    if (replaceMessageId && messages.findIndex((message) => message.id === replaceMessageId) < 0) return;

    const requestId = ++requestSeq.current;
    const controller = new AbortController();
    activeRequest.current = controller;

    if (replaceMessageId) {
      setOpenLogs(null);
      setMessages((items) => {
        const targetIndex = items.findIndex((message) => message.id === replaceMessageId);
        if (targetIndex < 0) return items;
        const next = items.slice(0, targetIndex + 1);
        next[targetIndex] = { ...next[targetIndex], text };
        return next;
      });
    } else {
      setDraft("");
      setMessages((items) => [...items, { id: makeMessageId(), role: "user", text }]);
    }

    setSending(true);
    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ thread_id: threadId.current, message: text }),
        signal: controller.signal,
      });
      const raw = await response.text();
      if (requestSeq.current !== requestId) return;
      let payload: Record<string, any>;
      try {
        payload = raw ? JSON.parse(raw) : {};
      } catch {
        throw new Error(response.ok ? "The assistant returned an invalid response." : `Assistant request failed (${response.status}).`);
      }
      if (!response.ok) throw new Error(apiError(payload, "Assistant request failed."));
      setMessages((items) => [...items, { id: makeMessageId(), role: "assistant", text: payload.answer, citations: payload.citations, traceId: payload.trace_id ?? undefined, chart: payload.chart ?? null, logPanel: payload.log_panel ?? null }]);
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") return;
      if (requestSeq.current !== requestId) return;
      setMessages((items) => [...items, { id: makeMessageId(), role: "assistant", text: error instanceof Error ? error.message : "Assistant request failed." }]);
    } finally {
      if (requestSeq.current === requestId) {
        activeRequest.current = null;
        setSending(false);
      }
    }
  };

  const startEdit = (message: TraceMessage) => {
    if (sending || message.role !== "user") return;
    setEditingMessageId(message.id);
    setEditDraft(message.text);
  };

  const cancelEdit = () => {
    setEditingMessageId(null);
    setEditDraft("");
  };

  const saveEdit = async () => {
    if (!editingMessageId) return;
    const messageId = editingMessageId;
    const text = editDraft;
    setEditingMessageId(null);
    setEditDraft("");
    await submitMessage(text, messageId);
  };

  const resetConversation = () => {
    stopGeneration();
    setMessages([{ id: makeMessageId(), role: "assistant", text: CHAT_ASSISTANT_GREETING }]);
    setDraft("");
    cancelEdit();
    setOpenLogs(null);
    setCopiedMessageId(null);
  };

  const renderMessage = (message: TraceMessage, index: number) => {
    const isEditing = editingMessageId === message.id;
    const canEdit = message.role === "user" && !sending && !isEditing;
    const canRetry = message.role === "assistant" && !sending && !editingMessageId && index > 0;
    return <div className={`message ${message.role}`} key={message.id}>
      {message.role === "assistant" && <div className="assistant-mini"><Sparkles size={11} /></div>}
      <div className={`message-content ${message.role}`}>
        <div className={`message-bubble${isEditing ? " editing" : ""}`}>
          {isEditing ? <>
          <textarea ref={editTextareaRef} className="message-editor" value={editDraft} onChange={(event) => setEditDraft(event.target.value)} onKeyDown={(event) => {
            if (event.key === "Escape") {
              event.preventDefault();
              cancelEdit();
            }
            if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
              event.preventDefault();
              void saveEdit();
            }
          }} rows={4} />
          <div className="message-edit-actions">
            <button className="secondary-button" onClick={cancelEdit} type="button">Cancel</button>
            <button className="primary-button" onClick={() => void saveEdit()} type="button">Save and resend</button>
          </div>
        </> : <>
          {message.role === "assistant" ? <MarkdownMessage text={message.text} /> : <div className="message-text">{message.text}</div>}
          {message.chart && <ChartCard chart={message.chart} />}
          {message.logPanel && <LogFileCard panel={message.logPanel} onView={() => setOpenLogs(message.logPanel!)} />}
          {message.citations?.length ? <div className="evidence-card"><div><span className="evidence-label">EVIDENCE</span><strong>{message.citations.join(" · ")}</strong></div><ArrowUpRight size={14} /></div> : null}
          {message.traceId ? <button className="trace-link" onClick={() => onOpenTrace(message.traceId!)} type="button"><GitBranch size={12} /> Open chatbot trace {message.traceId}</button> : null}
          </>}
        </div>
        <div className={`message-actions ${message.role}`}>
          <button className={`message-action${copiedMessageId === message.id ? " copied" : ""}`} onClick={() => void copyMessage(message)} title={copiedMessageId === message.id ? "Copied" : "Copy message text"} aria-label={copiedMessageId === message.id ? "Copied message text" : "Copy message text"} type="button">
            <Copy size={11} />
          </button>
          {message.role === "assistant" ? (
            <button className="message-action" onClick={() => void retryMessage(message)} title="Retry this response" aria-label="Retry this response" type="button" disabled={!canRetry}>
              <RotateCcw size={11} />
            </button>
          ) : canEdit ? (
            <button className="message-action" onClick={() => startEdit(message)} title="Edit message" aria-label="Edit message" type="button">
              <PencilLine size={11} />
            </button>
          ) : null}
        </div>
      </div>
    </div>;
  };

  return <aside className={`chat-panel ${collapsed ? "collapsed" : ""}`} style={{ ["--chat-panel-width" as string]: `${width}px` }}>
    <div className="chat-resize-handle" onPointerDown={collapsed ? undefined : onResizeStart} aria-hidden="true" />
    <div className="chat-header"><div className="chat-title"><div className="chat-icon"><Sparkles size={16} /></div><div><strong>Trace assistant</strong><span>Database-aware investigation</span></div></div><div className="chat-header-actions"><IconButton label={collapsed ? "Expand trace assistant" : "Collapse trace assistant"} onClick={onToggleCollapsed}>{collapsed ? <PanelLeftOpen size={16} /> : <PanelLeftClose size={16} />}</IconButton>{!collapsed && <IconButton label="Clear conversation" onClick={resetConversation}><X size={16} /></IconButton>}</div></div>
    <div className="chat-messages">{messages.map(renderMessage)}{sending && <div className="message assistant"><div className="assistant-mini"><RefreshCw size={11} className="spin" /></div><div className="message-content assistant"><div className="message-bubble">Investigating live logs…</div></div></div>}</div>
    <div className="chat-input"><textarea ref={textareaRef} value={draft} onChange={(event) => setDraft(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey && !sending && !editingMessageId) { event.preventDefault(); void submitMessage(draft); } }} placeholder="Ask about your traces…" rows={1} disabled={sending && !editingMessageId} /><button aria-label={sending ? "Stop generating" : "Send message"} onClick={() => sending ? stopGeneration() : void submitMessage(draft)} disabled={!sending && (!draft.trim() || Boolean(editingMessageId))}>{sending ? <Square size={12} /> : <Send size={15} />}</button></div><div className="chat-note"><ShieldCheck size={12} /> Responses use redacted project data</div>
    {openLogs && <LogPanelModal panel={openLogs} onClose={() => setOpenLogs(null)} />}
  </aside>;
}

function FilterBar({ search, setSearch, type, setType, range, setRange, onRefresh, refreshing }: { search: string; setSearch: (value: string) => void; type: string; setType: (value: string) => void; range: string; setRange: (value: string) => void; onRefresh: () => void; refreshing: boolean }) {
  return <div className="filter-bar"><div className="search-wrap"><Search size={16} /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search database logs, traces, models…" /></div><div className="filter-separator" /><div className="select-wrap"><Clock3 size={15} /><select value={range} onChange={(event) => setRange(event.target.value)}>{["Last 1 hour", "Last 24 hours", "Last 7 days", "Last 30 days", "All time"].map((item) => <option key={item}>{item}</option>)}</select><ChevronDown size={14} /></div><div className="select-wrap"><Filter size={15} /><select value={type} onChange={(event) => setType(event.target.value)}><option value="">All types</option>{Object.entries(typeLabels).map(([value, label]) => <option value={value} key={value}>{label}</option>)}</select><ChevronDown size={14} /></div><IconButton label="Refresh logs" onClick={onRefresh} disabled={refreshing}><RefreshCw size={15} className={refreshing ? "spin" : ""} /></IconButton></div>;
}


function LogsView({ onDashboard, spans, setSpans, selectedId, setSelectedId, search, setSearch }: { onDashboard: () => void; spans: Span[]; setSpans: React.Dispatch<React.SetStateAction<Span[]>>; selectedId: string; setSelectedId: (value: string) => void; search: string; setSearch: (value: string) => void }) {

  const [type, setType] = useState(""); const [range, setRange] = useState("Last 24 hours");

  const [total, setTotal] = useState(0); const [traceCount, setTraceCount] = useState(0); const [hasMore, setHasMore] = useState(false);

  const [loading, setLoading] = useState(true); const [error, setError] = useState(""); const [reload, setReload] = useState(0);

  const selectedRef = useRef(selectedId); selectedRef.current = selectedId;

  const fetchLogs = useCallback(async (offset = 0) => {

    setLoading(true); setError("");

    const params = new URLSearchParams({ search, period: periodValues[range], limit: "100", offset: String(offset) }); if (type) params.set("event_type", type);

    try {

      const response = await fetch(`/api/logs?${params}`); const payload = await response.json();

      if (!response.ok) throw new Error(apiError(payload, "Could not load logs."));

      const data = payload as LogsResponse;

      const orderedItems = orderSpansForWaterfall(data.items);

      setSpans((current) => orderSpansForWaterfall(offset ? [...current, ...orderedItems] : orderedItems)); setTotal(data.total); setTraceCount(data.trace_count); setHasMore(data.has_more);

      if (!offset && !orderedItems.some((span) => span.id === selectedRef.current)) setSelectedId(orderedItems[0]?.id ?? "");

    } catch (cause) { setError(cause instanceof Error ? cause.message : "Could not load logs."); if (!offset) setSpans([]); }

    finally { setLoading(false); }

  }, [range, reload, search, type]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { const timer = setTimeout(() => void fetchLogs(), 250); return () => clearTimeout(timer); }, [fetchLogs]);

  const selected = spans.find((span) => span.id === selectedId);

  return <><div className="page-heading"><div><div className="eyebrow">INVESTIGATE</div><h1>Logs</h1><p>Inspect agent activity stored by the connected backend.</p></div><div className="heading-actions"><ExportMenu rows={spans.map((span) => ({ ...span }))} baseName="auditagent-logs" label="Export loaded logs" /><button className="primary-button" onClick={onDashboard}><BarChart3 size={14} /> View dashboard</button></div></div>

    <FilterBar search={search} setSearch={setSearch} type={type} setType={setType} range={range} setRange={setRange} onRefresh={() => setReload((value) => value + 1)} refreshing={loading} />

    {error && <div className="api-error"><AlertCircle size={15} />{error}</div>}

    <div className="logs-layout"><section className="explorer-card"><div className="explorer-toolbar"><div><strong>Trace waterfall</strong><span>{formatNumber(total)} spans · {formatNumber(traceCount)} traces</span></div><div className="toolbar-actions"><span className="live-source"><span className="green-dot" /> Database</span></div></div><div className="waterfall-scroll"><div className="table-head"><span>TIMESTAMP (UTC)</span><span>SPAN</span><span>SPAN TYPE</span><span>MODEL</span><span>DURATION</span><span>COST</span><span>STATUS</span></div><div className="span-list">{loading && !spans.length ? <div className="no-results"><RefreshCw size={20} className="spin" /><strong>Loading backend logs</strong></div> : spans.length ? spans.map((span) => <SpanRow key={span.id} span={span} selected={selectedId === span.id} onSelect={() => setSelectedId(span.id)} />) : <div className="no-results"><Search size={20} /><strong>No spans found</strong><span>The backend returned no matching records.</span></div>}</div></div><div className="list-footer"><span>Showing {formatNumber(spans.length)} of {formatNumber(total)} spans</span>{hasMore && <button onClick={() => void fetchLogs(spans.length)} disabled={loading}>Load more <ArrowDown size={13} /></button>}</div></section><section className="detail-card"><DetailPanel span={selected} onViewTrace={() => selected && setSearch(selected.trace_id)} /></section></div>

  </>;

}



function ActivityChart({ data }: { data: DashboardData["activity"] }) {

  const width = 650, height = 150, max = Math.max(1, ...data.map((item) => item.traces));

  const points = data.map((item, index) => `${data.length < 2 ? width / 2 : index * width / (data.length - 1)},${height - item.traces / max * (height - 8)}`).join(" ");

  return <div className="activity-chart"><div className="chart-y"><span>{max}</span><span>{Math.round(max / 2)}</span><span>0</span></div><div className="chart-content"><div className="grid-lines"><i /><i /><i /></div>{data.length ? <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none"><polyline points={points} fill="none" stroke="#8290ff" strokeWidth="2.5" /></svg> : <div className="chart-empty">No trace activity</div>}<div className="chart-x"><span>{data[0] ? new Date(data[0].bucket).toLocaleString() : ""}</span><span>{data.at(-1) ? new Date(data.at(-1)!.bucket).toLocaleString() : ""}</span></div></div></div>;

}

function CostChart({ data }: { data: DashboardData["cost_by_model"] }) {

  const max = Math.max(1, ...data.map((item) => item.cost_usd));

  return <div className="bar-chart">{data.length ? data.map((item, index) => <div className="bar-row" key={item.model}><div className="bar-label"><span>{item.model}</span><strong>${item.cost_usd.toFixed(4)}</strong></div><div className="bar-track"><i style={{ width: `${item.cost_usd / max * 100}%`, background: ["#7d8cff", "#a58bfa", "#ee9a65", "#55c9a5"][index % 4] }} /></div></div>) : <div className="chart-empty">No model costs recorded</div>}</div>;

}

function formatTokenBucketLabel(value: string, range: TokenRange) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  if (range === "1m") return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
  if (range === "1d") return date.toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric" });
  return date.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
}

type TokenChartHover = {
  index: number;
  left: number;
  top: number;
  bucket: string;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
};

type CostChartHover = {
  index: number;
  left: number;
  top: number;
  bucket: string;
  cost_usd: number;
};

type BarChartHover = {
  index: number;
  left: number;
  top: number;
  bucket: string;
  value: number;
};

function TokenUsageChart({ data, range }: { data: TokenAnalyticsWindow["series"]; range: TokenRange }) {
  const width = 650;
  const height = 180;
  const max = Math.max(1, ...data.map((item) => item.total_tokens));
  const chartHeight = height - 24;
  const step = data.length ? width / data.length : width;
  const barWidth = Math.max(7, Math.min(24, step * 0.62));
  const xAxis = data.length ? [formatTokenBucketLabel(data[0].bucket, range), formatTokenBucketLabel(data.at(-1)!.bucket, range)] : ["", ""];
  const [hovered, setHovered] = useState<TokenChartHover | null>(null);
  const chartRef = useRef<HTMLDivElement>(null);

  const placeTooltip = (barCenterX: number, barTopY: number, barBottomY: number) => {
    const rect = chartRef.current?.getBoundingClientRect();
    if (!rect) return { left: 0, top: 0 };
    const tooltipWidth = 160;
    const tooltipHeight = 92;
    const anchorX = (barCenterX / width) * rect.width;
    const anchorY = (barTopY / height) * rect.height;
    const nextLeft = anchorX + 14;
    const left = nextLeft + tooltipWidth > rect.width ? Math.max(8, anchorX - tooltipWidth - 14) : nextLeft;
    const top = Math.max(8, Math.min(rect.height - tooltipHeight - 8, anchorY - 12));
    return { left, top };
  };

  return <div className="token-chart"><div className="chart-y"><span>{formatNumber(max)}</span><span>{formatNumber(Math.round(max / 2))}</span><span>0</span></div><div className="chart-content" ref={chartRef} onMouseLeave={() => setHovered(null)}><div className="grid-lines"><i /><i /><i /></div>{data.length ? <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none">{data.map((item, index) => {
    const x = index * step + (step - barWidth) / 2;
    const inputHeight = item.input_tokens / max * chartHeight;
    const outputHeight = item.output_tokens / max * chartHeight;
    const totalHeight = Math.max(1, inputHeight + outputHeight);
    const inputY = height - 12 - inputHeight;
    const outputY = height - 12 - inputHeight - outputHeight;
    const tooltip = placeTooltip(x + barWidth, Math.min(inputY, outputY), height - 12);
    return <g key={item.bucket} onMouseEnter={() => setHovered({ index, left: tooltip.left, top: tooltip.top, bucket: item.bucket, input_tokens: item.input_tokens, output_tokens: item.output_tokens, total_tokens: item.total_tokens })} onMouseMove={() => setHovered({ index, left: tooltip.left, top: tooltip.top, bucket: item.bucket, input_tokens: item.input_tokens, output_tokens: item.output_tokens, total_tokens: item.total_tokens })}><rect x={x} y={inputY} width={barWidth} height={inputHeight} fill="#7d8cff" rx="2" /><rect x={x} y={outputY} width={barWidth} height={outputHeight} fill="#ee9a65" rx="2" /><rect x={x} y={height - 12 - totalHeight} width={barWidth} height={Math.max(1, totalHeight)} fill="transparent" pointerEvents="all" /></g>;
  })}</svg> : <div className="chart-empty">No token activity</div>}{hovered && <div className="chart-tooltip" style={{ left: hovered.left, top: hovered.top }}><strong>{formatTokenBucketLabel(hovered.bucket, range)}</strong><span><i className="legend-blue" />Input <b>{formatNumber(hovered.input_tokens)}</b></span><span><i className="legend-orange" />Output <b>{formatNumber(hovered.output_tokens)}</b></span><span><i className="legend-total" />Total <b>{formatNumber(hovered.total_tokens)}</b></span></div>}<div className="chart-x"><span>{xAxis[0]}</span><span>{xAxis[1]}</span></div></div></div>;
}

function CostUsageChart({ data, range }: { data: CostAnalyticsWindow["series"]; range: TokenRange }) {
  const width = 650;
  const height = 180;
  const max = Math.max(0.0001, ...data.map((item) => item.cost_usd));
  const chartHeight = height - 24;
  const step = data.length ? width / data.length : width;
  const barWidth = Math.max(7, Math.min(24, step * 0.62));
  const xAxis = data.length ? [formatTokenBucketLabel(data[0].bucket, range), formatTokenBucketLabel(data.at(-1)!.bucket, range)] : ["", ""];
  const [hovered, setHovered] = useState<CostChartHover | null>(null);
  const chartRef = useRef<HTMLDivElement>(null);

  const placeTooltip = (barCenterX: number, barTopY: number) => {
    const rect = chartRef.current?.getBoundingClientRect();
    if (!rect) return { left: 0, top: 0 };
    const tooltipWidth = 145;
    const tooltipHeight = 64;
    const anchorX = (barCenterX / width) * rect.width;
    const anchorY = (barTopY / height) * rect.height;
    const nextLeft = anchorX + 14;
    const left = nextLeft + tooltipWidth > rect.width ? Math.max(8, anchorX - tooltipWidth - 14) : nextLeft;
    const top = Math.max(8, Math.min(rect.height - tooltipHeight - 8, anchorY - 12));
    return { left, top };
  };

  return <div className="token-chart cost-chart"><div className="chart-y"><span>{`$${max.toFixed(4)}`}</span><span>{`$${(max / 2).toFixed(4)}`}</span><span>$0</span></div><div className="chart-content" ref={chartRef} onMouseLeave={() => setHovered(null)}><div className="grid-lines"><i /><i /><i /></div>{data.length ? <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none">{data.map((item, index) => {
    const x = index * step + (step - barWidth) / 2;
    const barHeight = item.cost_usd / max * chartHeight;
    const y = height - 12 - barHeight;
    const tooltip = placeTooltip(x + barWidth, y);
    return <g key={item.bucket} onMouseEnter={() => setHovered({ index, left: tooltip.left, top: tooltip.top, bucket: item.bucket, cost_usd: item.cost_usd })} onMouseMove={() => setHovered({ index, left: tooltip.left, top: tooltip.top, bucket: item.bucket, cost_usd: item.cost_usd })}><rect x={x} y={y} width={barWidth} height={Math.max(1, barHeight)} fill="#55c9a5" rx="2" /><rect x={x} y={height - 12 - Math.max(1, barHeight)} width={barWidth} height={Math.max(1, barHeight)} fill="transparent" pointerEvents="all" /></g>;
  })}</svg> : <div className="chart-empty">No cost activity</div>}{hovered && <div className="chart-tooltip" style={{ left: hovered.left, top: hovered.top }}><strong>{formatTokenBucketLabel(hovered.bucket, range)}</strong><span><i className="legend-cost" />Cost <b>${hovered.cost_usd.toFixed(4)}</b></span></div>}<div className="chart-x"><span>{xAxis[0]}</span><span>{xAxis[1]}</span></div></div></div>;
}

type TrendChartHover = {
  index: number;
  left: string;
  top: string;
  bucket: string;
  value: number;
};

function TrendChart({
  data,
  range,
  emptyLabel,
  color,
  formatValue,
}: {
  data: { bucket: string; value: number }[];
  range: TokenRange;
  emptyLabel: string;
  color: string;
  formatValue: (value: number) => string;
}) {
  const width = 650;
  const height = 210;
  const max = Math.max(1, ...data.map((item) => item.value));
  const chartHeight = height - 34;
  const step = data.length ? width / data.length : width;
  const barWidth = Math.max(7, Math.min(24, step * 0.62));
  const xAxis = data.length ? [formatTokenBucketLabel(data[0].bucket, range), formatTokenBucketLabel(data.at(-1)!.bucket, range)] : ["", ""];
  const [hovered, setHovered] = useState<TrendChartHover | null>(null);

  return <div style={{ display: "flex", height: 198 }}><div className="chart-y"><span>{formatValue(max)}</span><span>{formatValue(max / 2)}</span><span>{formatValue(0)}</span></div><div className="chart-content" onMouseLeave={() => setHovered(null)}><div className="grid-lines"><i /><i /><i /></div>{data.length ? <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none">{data.map((item, index) => {
    const x = index * step + (step - barWidth) / 2;
    const valueHeight = item.value / max * chartHeight;
    const y = height - 12 - valueHeight;
    const tooltipLeft = Math.min(100 - 24, ((x + barWidth + 12) / width) * 100);
    const tooltipTop = Math.max(8, ((y - 14) / height) * 100);
    return <g key={item.bucket} onMouseEnter={() => setHovered({ index, left: `${tooltipLeft}%`, top: `${tooltipTop}%`, bucket: item.bucket, value: item.value })} onMouseMove={() => setHovered({ index, left: `${tooltipLeft}%`, top: `${tooltipTop}%`, bucket: item.bucket, value: item.value })}><rect x={x} y={y} width={barWidth} height={Math.max(1, valueHeight)} fill={color} rx="2" /><rect x={x} y={height - 12 - Math.max(1, valueHeight)} width={barWidth} height={Math.max(1, valueHeight)} fill="transparent" pointerEvents="all" /></g>;
  })}</svg> : <div className="chart-empty">{emptyLabel}</div>}{hovered && <div className="chart-tooltip" style={{ left: hovered.left, top: hovered.top }}><strong>{formatTokenBucketLabel(hovered.bucket, range)}</strong><span><i style={{ display: "inline-block", width: 6, height: 6, borderRadius: "50%", background: color, flexShrink: 0 }} />Value <b>{formatValue(hovered.value)}</b></span></div>}<div className="chart-x"><span>{xAxis[0]}</span><span>{xAxis[1]}</span></div></div></div>;
}

function MetricBarChart({
  data,
  range,
  emptyLabel,
  color,
  formatValue,
  label,
}: {
  data: { bucket: string; value: number }[];
  range: TokenRange;
  emptyLabel: string;
  color: string;
  formatValue: (value: number) => string;
  label: string;
}) {
  const width = 650;
  const height = 180;
  const max = Math.max(1, ...data.map((item) => item.value));
  const chartHeight = height - 24;
  const step = data.length ? width / data.length : width;
  const barWidth = Math.max(7, Math.min(24, step * 0.62));
  const xAxis = data.length ? [formatTokenBucketLabel(data[0].bucket, range), formatTokenBucketLabel(data.at(-1)!.bucket, range)] : ["", ""];
  const [hovered, setHovered] = useState<BarChartHover | null>(null);
  const chartRef = useRef<HTMLDivElement>(null);

  const placeTooltip = (barCenterX: number, barTopY: number) => {
    const rect = chartRef.current?.getBoundingClientRect();
    if (!rect) return { left: 0, top: 0 };
    const tooltipWidth = 162;
    const tooltipHeight = 64;
    const anchorX = (barCenterX / width) * rect.width;
    const anchorY = (barTopY / height) * rect.height;
    const nextLeft = anchorX + 14;
    const left = nextLeft + tooltipWidth > rect.width ? Math.max(8, anchorX - tooltipWidth - 14) : nextLeft;
    const top = Math.max(8, Math.min(rect.height - tooltipHeight - 8, anchorY - 12));
    return { left, top };
  };

  return <div style={{ display: "flex", height: 172 }}><div className="chart-y"><span>{formatValue(max)}</span><span>{formatValue(max / 2)}</span><span>{formatValue(0)}</span></div><div className="chart-content" ref={chartRef} onMouseLeave={() => setHovered(null)}><div className="grid-lines"><i /><i /><i /></div>{data.length ? <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none">{data.map((item, index) => {
    const x = index * step + (step - barWidth) / 2;
    const barHeight = item.value / max * chartHeight;
    const y = height - 12 - barHeight;
    const tooltip = placeTooltip(x + barWidth, y);
    return <g key={item.bucket} onMouseEnter={() => setHovered({ index, left: tooltip.left, top: tooltip.top, bucket: item.bucket, value: item.value })} onMouseMove={() => setHovered({ index, left: tooltip.left, top: tooltip.top, bucket: item.bucket, value: item.value })}><rect x={x} y={y} width={barWidth} height={Math.max(1, barHeight)} fill={color} rx="2" /><rect x={x} y={height - 12 - Math.max(1, barHeight)} width={barWidth} height={Math.max(1, barHeight)} fill="transparent" pointerEvents="all" /></g>;
  })}</svg> : <div className="chart-empty">{emptyLabel}</div>}{hovered && <div className="chart-tooltip" style={{ left: hovered.left, top: hovered.top }}><strong>{formatTokenBucketLabel(hovered.bucket, range)}</strong><span><i style={{ display: "inline-block", width: 6, height: 6, borderRadius: "50%", background: color, flexShrink: 0 }} />{label} <b>{formatValue(hovered.value)}</b></span></div>}<div className="chart-x"><span>{xAxis[0]}</span><span>{xAxis[1]}</span></div></div></div>;
}

type ToolBarChartHover = {
  index: number;
  left: number;
  top: number;
  tool_name: string;
  value: number;
};

function ToolMetricBarChart({
  data,
  emptyLabel,
  color,
  formatValue,
  label,
}: {
  data: { tool_name: string; value: number }[];
  emptyLabel: string;
  color: string;
  formatValue: (value: number) => string;
  label: string;
}) {
  const width = 650;
  const height = 210;
  const chartRef = useRef<HTMLDivElement>(null);
  const [hovered, setHovered] = useState<ToolBarChartHover | null>(null);
  const max = Math.max(1, ...data.map((item) => item.value));

  const step = data.length ? width / data.length : width;
  const barWidth = Math.max(14, Math.min(52, step * 0.52));
  const chartHeight = height - 44;

  const updateHover = (barLeftX: number, barTopY: number, item: { tool_name: string; value: number }, index: number) => {
    const chartRect = chartRef.current?.getBoundingClientRect();
    if (!chartRect) return;
    const anchorX = (barLeftX / width) * chartRect.width;
    const anchorY = (barTopY / height) * chartRect.height;
    const tooltipWidth = 182;
    const tooltipHeight = 70;
    const nextLeft = anchorX + 14;
    const left = nextLeft + tooltipWidth > chartRect.width ? Math.max(8, anchorX - tooltipWidth - 14) : nextLeft;
    const top = Math.max(8, Math.min(chartRect.height - tooltipHeight - 8, anchorY - tooltipHeight / 2));
    setHovered({ index, left, top, tool_name: item.tool_name, value: item.value });
  };

  return <div className="tool-chart" ref={chartRef} onMouseLeave={() => setHovered(null)}><div style={{ display: "flex", height: 198 }}><div className="chart-y"><span>{formatValue(max)}</span><span>{formatValue(max / 2)}</span><span>{formatValue(0)}</span></div><div className="chart-content tool-chart-content">{data.length ? <><div className="grid-lines"><i /><i /><i /></div><svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none">{data.map((item, index) => {
    const x = index * step + (step - barWidth) / 2;
    const barHeight = item.value / max * chartHeight;
    const y = height - 38 - barHeight;
    return <g key={item.tool_name} onMouseEnter={() => updateHover(x + barWidth, y, item, index)} onMouseMove={() => updateHover(x + barWidth, y, item, index)}><rect x={x} y={y} width={barWidth} height={Math.max(1, barHeight)} fill={color} rx="2" /><rect x={x} y={height - 38 - Math.max(1, barHeight)} width={barWidth} height={Math.max(1, barHeight)} fill="transparent" pointerEvents="all" /><title>{item.tool_name}</title></g>;
  })}</svg><div className="tool-axis" style={{ gridTemplateColumns: `repeat(${data.length}, minmax(0, 1fr))` }}>{data.map((item) => <span key={item.tool_name} title={item.tool_name}>{item.tool_name}</span>)}</div></> : <div className="chart-empty">{emptyLabel}</div>}{hovered && <div className="chart-tooltip tool-tooltip" style={{ left: hovered.left, top: hovered.top }}><strong>{hovered.tool_name}</strong><span><i style={{ display: "inline-block", width: 6, height: 6, borderRadius: "50%", background: color, flexShrink: 0 }} />{label} <b>{formatValue(hovered.value)}</b></span></div>}</div></div></div>;
}

function Reliability({ data }: { data: DashboardData["reliability"] }) {

  const total = data.success + data.error + data.running; const percent = total ? data.success / total * 100 : 0; const successEnd = total ? data.success / total * 100 : 0; const errorEnd = total ? (data.success + data.error) / total * 100 : 0;

  return <div className="donut-wrap"><div className="donut" style={{ background: `conic-gradient(#7d8cff 0 ${successEnd}%, #ee9a65 ${successEnd}% ${errorEnd}%, #e5bd63 ${errorEnd}% 100%)` }}><div className="donut-center"><strong>{percent.toFixed(1)}%</strong><span>success</span></div></div><div className="donut-legend"><span><i className="legend-blue" />Completed <strong>{formatNumber(data.success)}</strong></span><span><i className="legend-orange" />Errors <strong>{formatNumber(data.error)}</strong></span><span><i className="legend-running" />Running <strong>{formatNumber(data.running)}</strong></span></div></div>;

}

function Kpi({ title, value, delta, icon }: { title: string; value: string; delta?: number | null; icon: React.ReactNode }) {

  return <div className="kpi-card"><div className="kpi-top"><span>{title}</span><span className="kpi-icon">{icon}</span></div><div className="kpi-value">{value}</div><div className="kpi-bottom"><span className={`delta ${(delta ?? 0) >= 0 ? "positive" : "negative"}`}>{formatDelta(delta)}</span><span>{delta == null ? "" : "vs. previous period"}</span></div></div>;

}

function CostAndTokensCard({ tokenData, costData, range, setRange }: { tokenData: DashboardData["token_analytics"]; costData: DashboardData["cost_analytics"]; range: TokenRange; setRange: (value: TokenRange) => void }) {
  const tokenWindow = tokenData[range];
  const costWindow = costData[range];
  return <section className="analytics-card token-card dashboard-card-shell"><div className="card-heading dashboard-card-heading"><div><h2>Tokens & Cost</h2><p>Input, output, total tokens, and cost aggregated from the database.</p></div><div className="range-tabs">{(["1h", "1d", "1m"] as TokenRange[]).map((value) => <button key={value} className={range === value ? "range-tab active" : "range-tab"} onClick={() => setRange(value)} type="button">{tokenRangeLabels[value]}</button>)}</div></div><div className="token-summary"><div className="token-metric input"><span>Input tokens</span><strong>{formatNumber(tokenWindow.summary.input_tokens)}</strong></div><div className="token-metric output"><span>Output tokens</span><strong>{formatNumber(tokenWindow.summary.output_tokens)}</strong></div><div className="token-metric total"><span>Total tokens</span><strong>{formatNumber(tokenWindow.summary.total_tokens)}</strong></div></div><div className="token-legend"><span><i className="legend-blue" />Input</span><span><i className="legend-orange" />Output</span><span><i className="legend-total" />Total</span></div><div className="dashboard-chart-block"><div className="card-heading dashboard-card-heading dashboard-card-heading--compact"><div><h3>Tokens</h3><p>Bucketed input, output, and total token usage over the selected window.</p></div></div><TokenUsageChart data={tokenWindow.series} range={range} /></div><div className="cost-section"><div className="card-heading dashboard-card-heading dashboard-card-heading--compact cost-heading"><div><h3>Cost</h3><p>Bucketed spend over the same time window.</p></div><div className="cost-summary"><span>Total cost</span><strong>${costWindow.summary.cost_usd.toFixed(4)}</strong></div></div><div className="token-legend cost-legend"><span><i className="legend-cost" />Cost</span></div><CostUsageChart data={costWindow.series} range={range} /></div></section>;
}

function TraceAnalyticsCard({ traceData, range, setRange }: { traceData: DashboardData["trace_analytics"]; range: TokenRange; setRange: (value: TokenRange) => void }) {
  const window = traceData[range];
  const traceSeries = window.series.map((item) => ({ bucket: item.bucket, value: item.trace_count }));
  const latencySeries = window.series.map((item) => ({ bucket: item.bucket, value: item.avg_latency_ms }));
  const errorSeries = window.series.map((item) => ({ bucket: item.bucket, value: item.error_rate }));

  return <section className="analytics-card trace-card dashboard-card-shell"><div className="card-heading dashboard-card-heading"><div><h2>Traces</h2><p>Trace count, average latency, and error rate over the selected window.</p></div><div className="range-tabs">{(["1h", "1d", "1m"] as TokenRange[]).map((value) => <button key={value} className={range === value ? "range-tab active" : "range-tab"} onClick={() => setRange(value)} type="button">{tokenRangeLabels[value]}</button>)}</div></div><div className="dashboard-subgrid trace-grid"><div className="llm-metric-card dashboard-metric-card"><div className="card-heading dashboard-card-heading dashboard-card-heading--compact"><div><h3>Trace count</h3><p>Traces started in each bucket.</p></div></div><TrendChart data={traceSeries} range={range} emptyLabel="No traces recorded" color="#8290ff" formatValue={formatNumber} /></div><div className="llm-metric-card dashboard-metric-card"><div className="card-heading dashboard-card-heading dashboard-card-heading--compact"><div><h3>Average latency</h3><p>Average completed trace duration.</p></div></div><TrendChart data={latencySeries} range={range} emptyLabel="No trace latency data" color="#ee9a65" formatValue={formatDuration} /></div><div className="llm-metric-card dashboard-metric-card"><div className="card-heading dashboard-card-heading dashboard-card-heading--compact"><div><h3>Error rate</h3><p>Share of traces ending in an error state.</p></div></div><TrendChart data={errorSeries} range={range} emptyLabel="No trace error data" color="#e5bd63" formatValue={(value) => `${value.toFixed(1)}%`} /></div></div></section>;
}

function LlmAnalyticsCard({ llmData, range, setRange }: { llmData: DashboardData["llm_analytics"]; range: TokenRange; setRange: (value: TokenRange) => void }) {
  const window = llmData[range];
  const callSeries = window.series.map((item) => ({ bucket: item.bucket, value: item.call_count }));
  const latencySeries = window.series.map((item) => ({ bucket: item.bucket, value: item.avg_latency_ms }));

  return <section className="analytics-card llm-card dashboard-card-shell"><div className="card-heading dashboard-card-heading"><div><h2>LLM Calls</h2><p>LLM span volume and average latency over the selected window.</p></div><div className="range-tabs">{(["1h", "1d", "1m"] as TokenRange[]).map((value) => <button key={value} className={range === value ? "range-tab active" : "range-tab"} onClick={() => setRange(value)} type="button">{tokenRangeLabels[value]}</button>)}</div></div><div className="llm-summary"><div className="llm-metric"><span>Call count</span><strong>{formatNumber(window.summary.call_count)}</strong></div><div className="llm-metric"><span>Average latency</span><strong>{formatDuration(window.summary.avg_latency_ms)}</strong></div></div><div className="llm-grid"><div className="llm-metric-card dashboard-metric-card"><div className="card-heading dashboard-card-heading dashboard-card-heading--compact"><div><h3>Call count</h3><p>LLM spans recorded in each bucket.</p></div></div><MetricBarChart data={callSeries} range={range} emptyLabel="No LLM calls recorded" color="#7d8cff" formatValue={formatNumber} label="Calls" /></div><div className="llm-metric-card dashboard-metric-card"><div className="card-heading dashboard-card-heading dashboard-card-heading--compact"><div><h3>Average latency</h3><p>Average duration of LLM spans in each bucket.</p></div></div><MetricBarChart data={latencySeries} range={range} emptyLabel="No LLM latency data" color="#ee9a65" formatValue={formatDuration} label="Latency" /></div></div></section>;
}

function ToolAnalyticsCard({ toolData, range, setRange }: { toolData: DashboardData["tool_analytics"]; range: TokenRange; setRange: (value: TokenRange) => void }) {
  const window = toolData[range];
  const runSeries = window.series.map((item) => ({ tool_name: item.tool_name, value: item.run_count }));
  const errorSeries = window.series.map((item) => ({ tool_name: item.tool_name, value: item.error_rate }));
  const latencySeries = window.series.map((item) => ({ tool_name: item.tool_name, value: item.avg_latency_ms }));

  return <section className="analytics-card tool-card dashboard-card-shell"><div className="card-heading dashboard-card-heading"><div><h2>Tools</h2><p>Top 5 tools by run count, with error rate and average latency over the selected window.</p></div><div className="range-tabs">{(["1h", "1d", "1m"] as TokenRange[]).map((value) => <button key={value} className={range === value ? "range-tab active" : "range-tab"} onClick={() => setRange(value)} type="button">{tokenRangeLabels[value]}</button>)}</div></div><div className="tool-grid dashboard-subgrid"><div className="llm-metric-card dashboard-metric-card"><div className="card-heading dashboard-card-heading dashboard-card-heading--compact"><div><h3>Tool run counts</h3><p>Top 5 tools in the selected window, ranked by total runs.</p></div></div><ToolMetricBarChart data={runSeries} emptyLabel="No tool runs recorded" color="#7d8cff" formatValue={formatNumber} label="Runs" /></div><div className="llm-metric-card dashboard-metric-card"><div className="card-heading dashboard-card-heading dashboard-card-heading--compact"><div><h3>Error rate</h3><p>Share of tool spans that ended with an error.</p></div></div><ToolMetricBarChart data={errorSeries} emptyLabel="No tool error data" color="#e5bd63" formatValue={(value) => `${value.toFixed(1)}%`} label="Error rate" /></div><div className="llm-metric-card dashboard-metric-card"><div className="card-heading dashboard-card-heading dashboard-card-heading--compact"><div><h3>Average latency</h3><p>Average tool duration in the selected window.</p></div></div><ToolMetricBarChart data={latencySeries} emptyLabel="No tool latency data" color="#ee9a65" formatValue={formatDuration} label="Latency" /></div></div></section>;
}

function DashboardView({ onLogs }: { onLogs: () => void }) {

  const [period, setPeriod] = useState("24h"); const [data, setData] = useState<DashboardData | null>(null); const [error, setError] = useState(""); const [loading, setLoading] = useState(true);
  const [tokenRange, setTokenRange] = useState<TokenRange>("1d");
  const [traceRange, setTraceRange] = useState<TokenRange>("1d");
  const [llmRange, setLlmRange] = useState<TokenRange>("1d");
  const [toolRange, setToolRange] = useState<TokenRange>("1d");

  useEffect(() => { const controller = new AbortController(); setLoading(true); setError(""); fetch(`/api/dashboard?period=${period}`, { signal: controller.signal }).then(async (response) => { const payload = await response.json(); if (!response.ok) throw new Error(apiError(payload, "Could not load dashboard.")); setData(payload); }).catch((cause) => { if (cause.name !== "AbortError") setError(cause instanceof Error ? cause.message : "Could not load dashboard."); }).finally(() => setLoading(false)); return () => controller.abort(); }, [period]);

  const kpi = data?.kpis;

  return <><div className="page-heading dashboard-heading"><div><div className="eyebrow">OVERVIEW</div><h1>Dashboard</h1><p>Database-backed agent performance for the selected period.</p></div><div className="heading-actions"><button className="secondary-button" onClick={() => data && downloadJson("auditagent-dashboard.json", data)} disabled={!data}><Download size={14} /> Export report</button><button className="primary-button" onClick={onLogs}><Layers3 size={14} /> Open logs</button></div></div><div className="dashboard-filters"><div className="select-wrap"><Clock3 size={15} /><select value={period} onChange={(event) => setPeriod(event.target.value)}><option value="24h">Last 24 hours</option><option value="7d">Last 7 days</option><option value="30d">Last 30 days</option></select><ChevronDown size={14} /></div>{loading && <RefreshCw size={14} className="spin" />}</div>{error && <div className="api-error"><AlertCircle size={15} />{error}</div>}

    <div className="kpi-grid"><Kpi title="Total traces" value={formatNumber(kpi?.total_traces ?? 0)} delta={kpi?.deltas.total_traces} icon={<GitBranch size={16} />} /><Kpi title="Success rate" value={`${(kpi?.success_rate ?? 0).toFixed(1)}%`} delta={kpi?.deltas.success_rate} icon={<ShieldCheck size={16} />} /><Kpi title="Total cost" value={`$${(kpi?.total_cost_usd ?? 0).toFixed(4)}`} delta={kpi?.deltas.total_cost_usd} icon={<Zap size={16} />} /><Kpi title="Root p95 latency" value={formatDuration(kpi?.root_p95_duration_ms ?? 0)} icon={<Timer size={16} />} /></div>

    <CostAndTokensCard tokenData={data?.token_analytics ?? EMPTY_TOKEN_ANALYTICS} costData={data?.cost_analytics ?? EMPTY_COST_ANALYTICS} range={tokenRange} setRange={setTokenRange} />

    <TraceAnalyticsCard traceData={data?.trace_analytics ?? EMPTY_TRACE_ANALYTICS} range={traceRange} setRange={setTraceRange} />

    <LlmAnalyticsCard llmData={data?.llm_analytics ?? EMPTY_LLM_ANALYTICS} range={llmRange} setRange={setLlmRange} />

    <ToolAnalyticsCard toolData={data?.tool_analytics ?? EMPTY_TOOL_ANALYTICS} range={toolRange} setRange={setToolRange} />

    <div className="dashboard-grid"><section className="analytics-card activity-card"><div className="card-heading"><div><h2>Activity over time</h2><p>Trace volume returned by the backend.</p></div><div className="legend"><span><i className="legend-blue" />Traces</span></div></div><ActivityChart data={data?.activity ?? []} /></section><section className="analytics-card"><div className="card-heading"><div><h2>Cost by model</h2><p>Recorded LLM spend by model.</p></div><button className="card-link" onClick={onLogs}>View logs <ArrowUpRight size={13} /></button></div><CostChart data={data?.cost_by_model ?? []} /></section><section className="analytics-card"><div className="card-heading"><div><h2>Reliability</h2><p>Current trace outcomes.</p></div></div><Reliability data={data?.reliability ?? { success: 0, error: 0, running: 0 }} /></section><section className="analytics-card agent-card"><div className="card-heading"><div><h2>Agent performance</h2><p>Trace participation from recorded spans.</p></div></div><div className="agent-table"><div className="agent-table-head"><span>AGENT</span><span>TRACES</span><span>ERROR RATE</span><span>P95</span></div>{data?.agents.length ? data.agents.map((agent, index) => <button className="agent-row" key={agent.name} onClick={onLogs}><span><i className={`agent-dot ${["blue", "purple", "green", "orange"][index % 4]}`} />{agent.name}</span><strong>{formatNumber(agent.traces)}</strong><span className={agent.error_rate > 5 ? "error-text" : "muted-text"}>{agent.error_rate.toFixed(1)}%</span><span>{formatDuration(agent.p95_duration_ms)}</span><ArrowUpRight size={13} /></button>) : <div className="chart-empty">No named agents recorded</div>}</div></section></div>{data && <div className="dashboard-footer"><span><Database size={13} /> Updated {new Date(data.generated_at).toLocaleString()}</span><span><ShieldCheck size={13} /> Metrics use redacted project data</span></div>}

  </>;

}



export default function Home() {

  const [page, setPage] = useState<Page>("logs"); const [collapsed, setCollapsed] = useState(false); const [connected, setConnected] = useState<boolean | null>(null);

  const [spans, setSpans] = useState<Span[]>([]); const [selectedId, setSelectedId] = useState("");

  const [logSearch, setLogSearch] = useState("");

  const [chatCollapsed, setChatCollapsed] = useState(false);

  const [chatWidth, setChatWidth] = useState(292);

  const chatResizeState = useRef<{ startX: number; startWidth: number } | null>(null);

  const beginChatResize = (event: React.PointerEvent<HTMLDivElement>) => {

    if (chatCollapsed) return;

    event.preventDefault();

    chatResizeState.current = { startX: event.clientX, startWidth: chatWidth };

    const onMove = (moveEvent: PointerEvent) => {

      if (!chatResizeState.current) return;

      const nextWidth = Math.min(520, Math.max(260, chatResizeState.current.startWidth + (chatResizeState.current.startX - moveEvent.clientX)));

      setChatWidth(nextWidth);

    };

    const stop = () => {

      chatResizeState.current = null;

      window.removeEventListener("pointermove", onMove);

      window.removeEventListener("pointerup", stop);

      window.removeEventListener("pointercancel", stop);

    };

    window.addEventListener("pointermove", onMove);

    window.addEventListener("pointerup", stop);

    window.addEventListener("pointercancel", stop);

  };

  useEffect(() => { fetch("/api/health").then((response) => setConnected(response.ok)).catch(() => setConnected(false)); }, []);

  return <div className="app-shell" style={{ ["--chat-panel-width" as string]: `${chatCollapsed ? 66 : chatWidth}px`, ["--sidebar-width" as string]: `${collapsed ? 69 : 232}px` }}><AppSidebar page={page} setPage={setPage} collapsed={collapsed} setCollapsed={setCollapsed} /><div className="app-main"><Topbar page={page} connected={connected} /><main className="content">{page === "logs" ? <LogsView onDashboard={() => setPage("dashboard")} spans={spans} setSpans={setSpans} selectedId={selectedId} setSelectedId={setSelectedId} search={logSearch} setSearch={setLogSearch} /> : <DashboardView onLogs={() => setPage("logs")} />}</main></div><TraceChatPanel onOpenTrace={setLogSearch} width={chatWidth} collapsed={chatCollapsed} onToggleCollapsed={() => setChatCollapsed((value) => !value)} onResizeStart={beginChatResize} /></div>;
}







