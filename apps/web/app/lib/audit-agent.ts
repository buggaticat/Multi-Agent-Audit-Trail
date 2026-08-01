export type Page = "logs" | "dashboard";

export type SpanStatus = "success" | "error" | "running";

export type Span = {
  id: string;
  trace_id: string;
  parent_span_id: string | null;
  depth: number;
  name: string;
  event_type: string;
  agent_name: string;
  model: string | null;
  started_at: string | null;
  duration_ms: number | null;
  cost_usd: number | null;
  status: SpanStatus;
  input: unknown;
  output: unknown;
  tool_calls: unknown[];
  input_tokens: number | null;
  output_tokens: number | null;
  token_count: number | null;
  stop_reason: string | null;
  reasoning: string | null;
  summary: string;
  error: Record<string, unknown> | null;
  metadata: Record<string, unknown>;
};

export type LogsResponse = {
  items: Span[];
  total: number;
  trace_count: number;
  has_more: boolean;
  generated_at: string;
};

export type TokenRange = "1h" | "1d" | "1m";

export type TokenAnalyticsWindow = {
  summary: { input_tokens: number; output_tokens: number; total_tokens: number };
  series: { bucket: string; input_tokens: number; output_tokens: number; total_tokens: number }[];
};

export type CostAnalyticsWindow = {
  summary: { cost_usd: number };
  series: { bucket: string; cost_usd: number }[];
};

export type TraceAnalyticsWindow = {
  series: {
    bucket: string;
    trace_count: number;
    avg_latency_ms: number;
    error_rate: number;
  }[];
};

export type LlmAnalyticsWindow = {
  summary: { call_count: number; avg_latency_ms: number };
  series: { bucket: string; call_count: number; avg_latency_ms: number }[];
};

export type ToolAnalyticsWindow = {
  series: { tool_name: string; run_count: number; error_rate: number; avg_latency_ms: number }[];
};

export type DashboardData = {
  period: string;
  generated_at: string;
  kpis: {
    total_traces: number;
    success_rate: number;
    total_cost_usd: number;
    root_p95_duration_ms: number;
    deltas: Record<string, number | null>;
  };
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

type DashboardExportRow = {
  period: string | null;
  generated_at: string | null;
  section: string;
  range: string | null;
  bucket: string | null;
  name: string | null;
  total_traces: number | null;
  success_rate: number | null;
  total_cost_usd: number | null;
  root_p95_duration_ms: number | null;
  delta_total_traces: number | null;
  delta_success_rate: number | null;
  delta_total_cost_usd: number | null;
  traces: number | null;
  errors: number | null;
  model: string | null;
  cost_usd: number | null;
  success: number | null;
  error: number | null;
  running: number | null;
  trace_count: number | null;
  avg_latency_ms: number | null;
  error_rate: number | null;
  call_count: number | null;
  input_tokens: number | null;
  output_tokens: number | null;
  total_tokens: number | null;
  p95_duration_ms: number | null;
  run_count: number | null;
};

function createDashboardExportRow(section: string, overrides: Partial<DashboardExportRow> = {}): DashboardExportRow {
  return {
    period: null,
    generated_at: null,
    section,
    range: null,
    bucket: null,
    name: null,
    total_traces: null,
    success_rate: null,
    total_cost_usd: null,
    root_p95_duration_ms: null,
    delta_total_traces: null,
    delta_success_rate: null,
    delta_total_cost_usd: null,
    traces: null,
    errors: null,
    model: null,
    cost_usd: null,
    success: null,
    error: null,
    running: null,
    trace_count: null,
    avg_latency_ms: null,
    error_rate: null,
    call_count: null,
    input_tokens: null,
    output_tokens: null,
    total_tokens: null,
    p95_duration_ms: null,
    run_count: null,
    ...overrides,
  };
}

export function dashboardReportRows(data: DashboardData): Record<string, unknown>[] {
  const rows: DashboardExportRow[] = [
    createDashboardExportRow("kpis", {
      period: data.period,
      generated_at: data.generated_at,
      total_traces: data.kpis.total_traces,
      success_rate: data.kpis.success_rate,
      total_cost_usd: data.kpis.total_cost_usd,
      root_p95_duration_ms: data.kpis.root_p95_duration_ms,
      delta_total_traces: data.kpis.deltas.total_traces ?? null,
      delta_success_rate: data.kpis.deltas.success_rate ?? null,
      delta_total_cost_usd: data.kpis.deltas.total_cost_usd ?? null,
    }),
    createDashboardExportRow("reliability", {
      period: data.period,
      generated_at: data.generated_at,
      success: data.reliability.success,
      error: data.reliability.error,
      running: data.reliability.running,
    }),
    ...data.activity.map((item) =>
      createDashboardExportRow("activity", {
        period: data.period,
        generated_at: data.generated_at,
        bucket: item.bucket,
        traces: item.traces,
        errors: item.errors,
      }),
    ),
    ...data.cost_by_model.map((item) =>
      createDashboardExportRow("cost_by_model", {
        period: data.period,
        generated_at: data.generated_at,
        name: item.model,
        model: item.model,
        cost_usd: item.cost_usd,
      }),
    ),
    ...data.agents.map((item) =>
      createDashboardExportRow("agents", {
        period: data.period,
        generated_at: data.generated_at,
        name: item.name,
        traces: item.traces,
        error_rate: item.error_rate,
        p95_duration_ms: item.p95_duration_ms,
      }),
    ),
  ];

  for (const [range, window] of Object.entries(data.cost_analytics)) {
    rows.push(
      ...window.series.map((item) =>
        createDashboardExportRow("cost_analytics", {
          period: data.period,
          generated_at: data.generated_at,
          range,
          bucket: item.bucket,
          cost_usd: item.cost_usd,
        }),
      ),
    );
  }

  for (const [range, window] of Object.entries(data.trace_analytics)) {
    rows.push(
      ...window.series.map((item) =>
        createDashboardExportRow("trace_analytics", {
          period: data.period,
          generated_at: data.generated_at,
          range,
          bucket: item.bucket,
          trace_count: item.trace_count,
          avg_latency_ms: item.avg_latency_ms,
          error_rate: item.error_rate,
        }),
      ),
    );
  }

  for (const [range, window] of Object.entries(data.llm_analytics)) {
    rows.push(
      ...window.series.map((item) =>
        createDashboardExportRow("llm_analytics", {
          period: data.period,
          generated_at: data.generated_at,
          range,
          bucket: item.bucket,
          call_count: item.call_count,
          avg_latency_ms: item.avg_latency_ms,
        }),
      ),
    );
  }

  for (const [range, window] of Object.entries(data.tool_analytics)) {
    rows.push(
      ...window.series.map((item) =>
        createDashboardExportRow("tool_analytics", {
          period: data.period,
          generated_at: data.generated_at,
          range,
          name: item.tool_name,
          run_count: item.run_count,
          error_rate: item.error_rate,
          avg_latency_ms: item.avg_latency_ms,
        }),
      ),
    );
  }

  for (const [range, window] of Object.entries(data.token_analytics)) {
    rows.push(
      ...window.series.map((item) =>
        createDashboardExportRow("token_analytics", {
          period: data.period,
          generated_at: data.generated_at,
          range,
          bucket: item.bucket,
          input_tokens: item.input_tokens,
          output_tokens: item.output_tokens,
          total_tokens: item.total_tokens,
        }),
      ),
    );
  }

  return rows;
}

export type ChatChart = {
  title?: string;
  row_count?: number;
  sql?: string;
  figure?: {
    data?: Array<Record<string, unknown>>;
    layout?: { title?: { text?: string } | string } & Record<string, unknown>;
  };
};

export type ChatLogPanel = {
  title?: string;
  row_count?: number;
  sql?: string;
  rows?: Record<string, unknown>[];
};

export type TraceMessage = {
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

export type ChatHistoryMessage = {
  id: string;
  role: "assistant" | "user";
  text: string;
  checkpoint_id: string;
  fork_from_checkpoint_id?: string | null;
  citations?: string[];
  chart?: ChatChart | null;
  log_panel?: ChatLogPanel | null;
};

export type ChatHistoryResponse = {
  thread_id: string;
  current_checkpoint_id: string | null;
  messages: ChatHistoryMessage[];
};

export type TimestampParts = { date: string; time: string };

export type ExportFormat = "json" | "csv" | "sqlite";

type SaveFilePickerOptions = {
  suggestedName?: string;
  types?: Array<{ description?: string; accept: Record<string, string[]> }>;
};

type SaveFileHandle = {
  createWritable: () => Promise<{ write: (blob: Blob) => Promise<void>; close: () => Promise<void> }>;
};

export const CHAT_ASSISTANT_GREETING =
  "Ask me to investigate traces, errors, latency, or spend in your connected project.";

export const CHAT_GREET_MESSAGE: TraceMessage = {
  id: "greeting",
  role: "assistant",
  text: CHAT_ASSISTANT_GREETING,
};

export const typeLabels: Record<string, string> = {
  llm: "LLM",
  tool: "Tool",
  function: "Function",
  task: "Task",
  reasoning: "Reason",
  compaction: "Compact",
};

export const typeClass: Record<string, string> = {
  llm: "blue",
  tool: "purple",
  function: "purple",
  task: "green",
  reasoning: "yellow",
  compaction: "yellow",
};

export const periodValues: Record<string, string> = {
  "Last 1 hour": "1h",
  "Last 24 hours": "24h",
  "Last 7 days": "7d",
  "Last 30 days": "30d",
  "All time": "all",
};

export const tokenRangeLabels: Record<TokenRange, string> = {
  "1h": "1h",
  "1d": "1d",
  "1m": "1m",
};

export const EMPTY_TOKEN_WINDOW: TokenAnalyticsWindow = {
  summary: { input_tokens: 0, output_tokens: 0, total_tokens: 0 },
  series: [],
};

export const EMPTY_TOKEN_ANALYTICS: DashboardData["token_analytics"] = {
  "1h": EMPTY_TOKEN_WINDOW,
  "1d": EMPTY_TOKEN_WINDOW,
  "1m": EMPTY_TOKEN_WINDOW,
};

export const EMPTY_COST_WINDOW: CostAnalyticsWindow = {
  summary: { cost_usd: 0 },
  series: [],
};

export const EMPTY_COST_ANALYTICS: DashboardData["cost_analytics"] = {
  "1h": EMPTY_COST_WINDOW,
  "1d": EMPTY_COST_WINDOW,
  "1m": EMPTY_COST_WINDOW,
};

export const EMPTY_TRACE_WINDOW: TraceAnalyticsWindow = {
  series: [],
};

export const EMPTY_TRACE_ANALYTICS: DashboardData["trace_analytics"] = {
  "1h": EMPTY_TRACE_WINDOW,
  "1d": EMPTY_TRACE_WINDOW,
  "1m": EMPTY_TRACE_WINDOW,
};

export const EMPTY_LLM_WINDOW: LlmAnalyticsWindow = {
  summary: { call_count: 0, avg_latency_ms: 0 },
  series: [],
};

export const EMPTY_LLM_ANALYTICS: DashboardData["llm_analytics"] = {
  "1h": EMPTY_LLM_WINDOW,
  "1d": EMPTY_LLM_WINDOW,
  "1m": EMPTY_LLM_WINDOW,
};

export const EMPTY_TOOL_WINDOW: ToolAnalyticsWindow = {
  series: [],
};

export const EMPTY_TOOL_ANALYTICS: DashboardData["tool_analytics"] = {
  "1h": EMPTY_TOOL_WINDOW,
  "1d": EMPTY_TOOL_WINDOW,
  "1m": EMPTY_TOOL_WINDOW,
};

export function apiError(payload: unknown, fallback: string): string {
  return payload && typeof payload === "object" && "detail" in payload
    ? String((payload as { detail: unknown }).detail)
    : fallback;
}

export function formatCost(value: number | null) {
  return value == null ? "-" : `$${value.toFixed(5)}`;
}

export function formatDuration(value: number | null) {
  if (value == null) return "-";
  return value >= 1000 ? `${(value / 1000).toFixed(2)}s` : `${Math.round(value)}ms`;
}

export function formatNumber(value: number) {
  return new Intl.NumberFormat().format(value);
}

export function formatDelta(value: number | null | undefined) {
  return value == null ? "No prior data" : `${value >= 0 ? "+" : ""}${value.toFixed(1)}%`;
}

export function findLastIndex<T>(items: T[], predicate: (item: T, index: number) => boolean) {
  for (let index = items.length - 1; index >= 0; index -= 1) {
    if (predicate(items[index], index)) return index;
  }
  return -1;
}

export async function copyTextToClipboard(text: string) {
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

export function formatUtcTimestamp(value: string | null): TimestampParts | null {
  if (!value) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  const pad = (input: number) => String(input).padStart(2, "0");
  return {
    date: `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())}`,
    time: `${pad(date.getUTCHours())}:${pad(date.getUTCMinutes())}:${pad(date.getUTCSeconds())}`,
  };
}

export function compareSpansOldestFirst(left: Span, right: Span) {
  const leftTime = left.started_at ? Date.parse(left.started_at) : Number.POSITIVE_INFINITY;
  const rightTime = right.started_at ? Date.parse(right.started_at) : Number.POSITIVE_INFINITY;
  return leftTime - rightTime || left.id.localeCompare(right.id);
}

export function orderSpansForWaterfall(spans: Span[]) {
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

export function downloadJson(name: string, value: unknown) {
  triggerBrowserDownload(new Blob([JSON.stringify(value, null, 2)], { type: "application/json" }), name);
}

function triggerBrowserDownload(blob: Blob, suggestedName: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = suggestedName;
  link.style.display = "none";
  document.body?.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}

export function humanizeKey(key: string) {
  return key
    .replaceAll("_", " ")
    .replace(/([a-z])([A-Z])/g, "$1 $2")
    .replace(/^./, (char) => char.toUpperCase());
}

export function formatCell(value: unknown) {
  if (value == null) return "-";
  if (typeof value === "number") return Number.isFinite(value) ? value.toLocaleString() : String(value);
  if (typeof value === "boolean") return value ? "true" : "false";
  if (typeof value === "string") return value;
  return JSON.stringify(value);
}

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

  triggerBrowserDownload(blob, suggestedName);
}

export async function exportRows(rows: Record<string, unknown>[], format: ExportFormat, baseName: string) {
  if (!rows.length) return;

  const extension = format === "sqlite" ? "sqlite" : format;
  const mimeType =
    format === "json" ? "application/json" : format === "csv" ? "text/csv" : "application/x-sqlite3";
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

  const blob = new Blob(
    [format === "csv" ? rowsToCsv(rows) : JSON.stringify(rows, null, 2)],
    { type: format === "csv" ? "text/csv" : "application/json" },
  );
  await saveBlob(blob, suggestedName, handlePromise);
}

export function formatTokenBucketLabel(value: string, range: TokenRange) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  if (range === "1m") return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
  if (range === "1d") {
    return date.toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric" });
  }
  return date.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
}
