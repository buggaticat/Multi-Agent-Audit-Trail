import React, { useState } from "react";
import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { TraceChatPanel } from "@/app/components/chat-panel";
import { AppSidebar, Topbar } from "@/app/components/common";
import { DashboardView } from "@/app/components/dashboard-view";
import { LogsView } from "@/app/components/logs-view";
import { exportRows } from "@/app/lib/audit-agent";
import type { Span, TokenRange } from "@/app/lib/audit-agent";

vi.mock("@/app/lib/audit-agent", async () => {
  const actual = await vi.importActual<typeof import("@/app/lib/audit-agent")>("@/app/lib/audit-agent");
  return {
    ...actual,
    exportRows: vi.fn(),
  };
});

function createResponse(payload: unknown, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function installFetchMock(handler: (url: string, init?: RequestInit) => Response | Promise<Response>) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.toString();
      return handler(url, init);
    }) as typeof fetch,
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

test("sidebar and topbar expose the current app state", () => {
  const setPage = vi.fn();
  const setCollapsed = vi.fn();

  render(React.createElement(AppSidebar, { page: "logs", setPage, collapsed: false, setCollapsed }));
  expect(screen.getByRole("button", { name: "Dashboard" })).toBeVisible();

  fireEvent.click(screen.getByRole("button", { name: "Dashboard" }));
  fireEvent.click(screen.getByRole("button", { name: "Collapse sidebar" }));

  expect(setPage).toHaveBeenCalledWith("dashboard");
  expect(setCollapsed).toHaveBeenCalledWith(true);

  render(React.createElement(Topbar, { page: "dashboard", connected: true }));
  expect(screen.getByText("Backend connected")).toBeVisible();
});

test("logs view renders fetched spans and the selected span detail", async () => {
  const onDashboard = vi.fn();
  const logsPayload = {
    items: [
      {
        id: "span-root",
        trace_id: "trace-1",
        parent_span_id: null,
        depth: 0,
        name: "Root span",
        event_type: "llm",
        agent_name: "Planner",
        model: "gpt-4o",
        started_at: "2026-07-29T00:00:00Z",
        duration_ms: 125,
        cost_usd: 0.12,
        status: "error",
        input: { prompt: "Draft a plan" },
        output: { answer: "Plan ready" },
        tool_calls: [{ id: "call-1", name: "search_web" }],
        input_tokens: 10,
        output_tokens: 20,
        token_count: 30,
        stop_reason: "completed",
        reasoning: "I searched the project docs first.",
        summary: "Root summary",
        error: { type: "TimeoutError", message: "Timed out waiting for retry" },
        metadata: { request_id: "req-1", agent_role: "planner" },
      },
      {
        id: "span-child",
        trace_id: "trace-1",
        parent_span_id: "span-root",
        depth: 1,
        name: "Tool call",
        event_type: "tool",
        agent_name: "Planner",
        model: "gpt-4o",
        started_at: "2026-07-29T00:00:10Z",
        duration_ms: 25,
        cost_usd: 0.01,
        status: "success",
        input: { prompt: "Follow up" },
        output: { answer: "Child answer" },
        tool_calls: [{ id: "call-2", name: "lookup" }],
        input_tokens: 0,
        output_tokens: 0,
        token_count: 0,
        stop_reason: "completed",
        reasoning: "Child reasoning",
        summary: "Child summary",
        error: null,
        metadata: { tool_name: "search" },
      },
    ],
    total: 2,
    trace_count: 1,
    has_more: false,
    generated_at: "2026-07-29T00:00:00Z",
  };

  installFetchMock(async (url) => {
    expect(url).toContain("/api/logs?");
    return createResponse(logsPayload);
  });

  function Harness() {
    const [spans, setSpans] = useState<Span[]>([]);
    const [selectedId, setSelectedId] = useState("");
    const [search, setSearch] = useState("");

    return React.createElement(LogsView, {
      onDashboard,
      spans,
      setSpans,
      selectedId,
      setSelectedId,
      search,
      setSearch,
    });
  }

  render(React.createElement(Harness));

  await screen.findByRole("button", { name: /Root span/ });
  expect(screen.getByText("Input data")).toBeVisible();
  expect(screen.getByText(/"prompt": "Draft a plan"/)).toBeVisible();
  expect(screen.getByText(/"type": "TimeoutError"/)).toBeVisible();
  expect(screen.getByText("I searched the project docs first.")).toBeVisible();
  expect(screen.getByText(/"name": "search_web"/)).toBeVisible();
  expect(screen.getByText("completed")).toBeVisible();
  expect(screen.getByText(/"request_id": "req-1"/)).toBeVisible();

  fireEvent.click(screen.getByRole("button", { name: /view dashboard/i }));
  expect(onDashboard).toHaveBeenCalled();

  fireEvent.click(screen.getByRole("button", { name: /Tool call/i }));
  expect(screen.getByText("Child reasoning")).toBeVisible();
  expect(screen.getByText(/"name": "lookup"/)).toBeVisible();
  expect(screen.getByText(/"tool_name": "search"/)).toBeVisible();
});

test("dashboard view renders chart data from the fixture payload", async () => {
  const onLogs = vi.fn();
  const dashboardPayloads: Record<TokenRange, Record<string, unknown>> = {
    "1h": {
      period: "1h",
      generated_at: "2026-07-29T00:00:00Z",
      kpis: {
        total_traces: 1,
        success_rate: 100,
        total_cost_usd: 0.125,
        root_p95_duration_ms: 125,
        deltas: { total_traces: 0, success_rate: 0, total_cost_usd: 0 },
      },
      activity: [{ bucket: "2026-07-29T00:00:00Z", traces: 1, errors: 0 }],
      cost_by_model: [{ model: "gpt-4o", cost_usd: 0.3333 }],
      cost_analytics: {
        "1h": { summary: { cost_usd: 0.25 }, series: [{ bucket: "2026-07-29T00:00:00Z", cost_usd: 0.25 }] },
        "1d": { summary: { cost_usd: 2.5 }, series: [{ bucket: "2026-07-29T00:00:00Z", cost_usd: 2.5 }] },
        "1m": { summary: { cost_usd: 25 }, series: [{ bucket: "2026-07-29T00:00:00Z", cost_usd: 25 }] },
      },
      trace_analytics: {
        "1h": { series: [{ bucket: "2026-07-29T00:00:00Z", trace_count: 1, avg_latency_ms: 125, error_rate: 0 }] },
        "1d": { series: [{ bucket: "2026-07-29T00:00:00Z", trace_count: 3, avg_latency_ms: 300, error_rate: 33.3 }] },
        "1m": { series: [{ bucket: "2026-07-29T00:00:00Z", trace_count: 9, avg_latency_ms: 900, error_rate: 11.1 }] },
      },
      llm_analytics: {
        "1h": { summary: { call_count: 1, avg_latency_ms: 25 }, series: [{ bucket: "2026-07-29T00:00:00Z", call_count: 1, avg_latency_ms: 25 }] },
        "1d": { summary: { call_count: 4, avg_latency_ms: 250 }, series: [{ bucket: "2026-07-29T00:00:00Z", call_count: 4, avg_latency_ms: 250 }] },
        "1m": { summary: { call_count: 12, avg_latency_ms: 1250 }, series: [{ bucket: "2026-07-29T00:00:00Z", call_count: 12, avg_latency_ms: 1250 }] },
      },
      tool_analytics: {
        "1h": { series: [{ tool_name: "search_web", run_count: 1, error_rate: 0, avg_latency_ms: 25 }] },
        "1d": { series: [{ tool_name: "search_web", run_count: 4, error_rate: 25, avg_latency_ms: 150 }] },
        "1m": { series: [{ tool_name: "search_web", run_count: 12, error_rate: 8.3, avg_latency_ms: 300 }] },
      },
      reliability: { success: 1, error: 0, running: 0 },
      token_analytics: {
        "1h": { summary: { input_tokens: 2, output_tokens: 3, total_tokens: 5 }, series: [{ bucket: "2026-07-29T00:00:00Z", input_tokens: 2, output_tokens: 3, total_tokens: 5 }] },
        "1d": { summary: { input_tokens: 20, output_tokens: 30, total_tokens: 50 }, series: [{ bucket: "2026-07-29T00:00:00Z", input_tokens: 20, output_tokens: 30, total_tokens: 50 }] },
        "1m": { summary: { input_tokens: 200, output_tokens: 300, total_tokens: 500 }, series: [{ bucket: "2026-07-29T00:00:00Z", input_tokens: 200, output_tokens: 300, total_tokens: 500 }] },
      },
      agents: [{ name: "Planner", traces: 1, error_rate: 0, p95_duration_ms: 125 }],
    },
    "1d": {
      period: "1d",
      generated_at: "2026-07-29T00:00:00Z",
      kpis: {
        total_traces: 3,
        success_rate: 66.7,
        total_cost_usd: 1.2345,
        root_p95_duration_ms: 1200,
        deltas: { total_traces: 1, success_rate: -2.5, total_cost_usd: 0.25 },
      },
      activity: [{ bucket: "2026-07-29T00:00:00Z", traces: 2, errors: 1 }],
      cost_by_model: [{ model: "gpt-4o", cost_usd: 1.1111 }],
      cost_analytics: {
        "1h": { summary: { cost_usd: 0.25 }, series: [{ bucket: "2026-07-29T00:00:00Z", cost_usd: 0.25 }] },
        "1d": { summary: { cost_usd: 2.5 }, series: [{ bucket: "2026-07-29T00:00:00Z", cost_usd: 2.5 }] },
        "1m": { summary: { cost_usd: 25 }, series: [{ bucket: "2026-07-29T00:00:00Z", cost_usd: 25 }] },
      },
      trace_analytics: {
        "1h": { series: [{ bucket: "2026-07-29T00:00:00Z", trace_count: 1, avg_latency_ms: 125, error_rate: 0 }] },
        "1d": { series: [{ bucket: "2026-07-29T00:00:00Z", trace_count: 3, avg_latency_ms: 300, error_rate: 33.3 }] },
        "1m": { series: [{ bucket: "2026-07-29T00:00:00Z", trace_count: 9, avg_latency_ms: 900, error_rate: 11.1 }] },
      },
      llm_analytics: {
        "1h": { summary: { call_count: 1, avg_latency_ms: 25 }, series: [{ bucket: "2026-07-29T00:00:00Z", call_count: 1, avg_latency_ms: 25 }] },
        "1d": { summary: { call_count: 4, avg_latency_ms: 250 }, series: [{ bucket: "2026-07-29T00:00:00Z", call_count: 4, avg_latency_ms: 250 }] },
        "1m": { summary: { call_count: 12, avg_latency_ms: 1250 }, series: [{ bucket: "2026-07-29T00:00:00Z", call_count: 12, avg_latency_ms: 1250 }] },
      },
      tool_analytics: {
        "1h": { series: [{ tool_name: "search_web", run_count: 1, error_rate: 0, avg_latency_ms: 25 }] },
        "1d": { series: [{ tool_name: "search_web", run_count: 4, error_rate: 25, avg_latency_ms: 150 }] },
        "1m": { series: [{ tool_name: "search_web", run_count: 12, error_rate: 8.3, avg_latency_ms: 300 }] },
      },
      reliability: { success: 2, error: 1, running: 0 },
      token_analytics: {
        "1h": { summary: { input_tokens: 2, output_tokens: 3, total_tokens: 5 }, series: [{ bucket: "2026-07-29T00:00:00Z", input_tokens: 2, output_tokens: 3, total_tokens: 5 }] },
        "1d": { summary: { input_tokens: 20, output_tokens: 30, total_tokens: 50 }, series: [{ bucket: "2026-07-29T00:00:00Z", input_tokens: 20, output_tokens: 30, total_tokens: 50 }] },
        "1m": { summary: { input_tokens: 200, output_tokens: 300, total_tokens: 500 }, series: [{ bucket: "2026-07-29T00:00:00Z", input_tokens: 200, output_tokens: 300, total_tokens: 500 }] },
      },
      agents: [{ name: "Planner", traces: 2, error_rate: 0, p95_duration_ms: 450 }],
    },
    "1m": {
      period: "1m",
      generated_at: "2026-07-29T00:00:00Z",
      kpis: {
        total_traces: 9,
        success_rate: 80,
        total_cost_usd: 9.8765,
        root_p95_duration_ms: 3600,
        deltas: { total_traces: 4, success_rate: 5, total_cost_usd: 1.5 },
      },
      activity: [{ bucket: "2026-07-29T00:00:00Z", traces: 9, errors: 2 }],
      cost_by_model: [{ model: "gpt-4o", cost_usd: 9.9991 }],
      cost_analytics: {
        "1h": { summary: { cost_usd: 0.25 }, series: [{ bucket: "2026-07-29T00:00:00Z", cost_usd: 0.25 }] },
        "1d": { summary: { cost_usd: 2.5 }, series: [{ bucket: "2026-07-29T00:00:00Z", cost_usd: 2.5 }] },
        "1m": { summary: { cost_usd: 25 }, series: [{ bucket: "2026-07-29T00:00:00Z", cost_usd: 25 }] },
      },
      trace_analytics: {
        "1h": { series: [{ bucket: "2026-07-29T00:00:00Z", trace_count: 1, avg_latency_ms: 125, error_rate: 0 }] },
        "1d": { series: [{ bucket: "2026-07-29T00:00:00Z", trace_count: 3, avg_latency_ms: 300, error_rate: 33.3 }] },
        "1m": { series: [{ bucket: "2026-07-29T00:00:00Z", trace_count: 9, avg_latency_ms: 900, error_rate: 11.1 }] },
      },
      llm_analytics: {
        "1h": { summary: { call_count: 1, avg_latency_ms: 25 }, series: [{ bucket: "2026-07-29T00:00:00Z", call_count: 1, avg_latency_ms: 25 }] },
        "1d": { summary: { call_count: 4, avg_latency_ms: 250 }, series: [{ bucket: "2026-07-29T00:00:00Z", call_count: 4, avg_latency_ms: 250 }] },
        "1m": { summary: { call_count: 12, avg_latency_ms: 1250 }, series: [{ bucket: "2026-07-29T00:00:00Z", call_count: 12, avg_latency_ms: 1250 }] },
      },
      tool_analytics: {
        "1h": { series: [{ tool_name: "search_web", run_count: 1, error_rate: 0, avg_latency_ms: 25 }] },
        "1d": { series: [{ tool_name: "search_web", run_count: 4, error_rate: 25, avg_latency_ms: 150 }] },
        "1m": { series: [{ tool_name: "search_web", run_count: 12, error_rate: 8.3, avg_latency_ms: 300 }] },
      },
      reliability: { success: 7, error: 2, running: 0 },
      token_analytics: {
        "1h": { summary: { input_tokens: 2, output_tokens: 3, total_tokens: 5 }, series: [{ bucket: "2026-07-29T00:00:00Z", input_tokens: 2, output_tokens: 3, total_tokens: 5 }] },
        "1d": { summary: { input_tokens: 20, output_tokens: 30, total_tokens: 50 }, series: [{ bucket: "2026-07-29T00:00:00Z", input_tokens: 20, output_tokens: 30, total_tokens: 50 }] },
        "1m": { summary: { input_tokens: 200, output_tokens: 300, total_tokens: 500 }, series: [{ bucket: "2026-07-29T00:00:00Z", input_tokens: 200, output_tokens: 300, total_tokens: 500 }] },
      },
      agents: [{ name: "Planner", traces: 9, error_rate: 11.1, p95_duration_ms: 1200 }],
    },
  };

  installFetchMock(async (url) => {
    const parsed = new URL(url, "http://localhost");
    const period = (parsed.searchParams.get("period") as TokenRange | null) ?? "1d";
    expect(parsed.pathname).toBe("/api/dashboard");
    return createResponse(dashboardPayloads[period]);
  });

  render(React.createElement(DashboardView, { onLogs }));

  await screen.findByRole("heading", { name: "Dashboard" });
  expect(screen.getByText("Total traces")).toBeVisible();
  expect(screen.getAllByText("$2.5000").length).toBeGreaterThan(0);
  expect(screen.getAllByText("250ms").length).toBeGreaterThan(0);
  expect(screen.getAllByRole("button", { name: "1h" })).toHaveLength(1);
  expect(screen.getAllByRole("button", { name: "1d" })).toHaveLength(1);
  expect(screen.getAllByRole("button", { name: "1m" })).toHaveLength(1);
  expect(screen.getAllByText("search_web").length).toBeGreaterThan(0);
  expect(screen.getAllByText("Planner").length).toBeGreaterThan(0);

  fireEvent.click(screen.getByRole("button", { name: "Export report" }));
  expect(screen.getByRole("button", { name: "JSON" })).toBeVisible();
  expect(screen.getByRole("button", { name: "CSV" })).toBeVisible();
  expect(screen.queryByRole("button", { name: "SQLite" })).toBeNull();

  fireEvent.click(screen.getByRole("button", { name: "CSV" }));
  await waitFor(() => {
    expect(exportRows).toHaveBeenCalledWith(expect.any(Array), "csv", "auditagent-dashboard");
  });

  fireEvent.click(screen.getByRole("button", { name: "1h" }));
  await waitFor(() => expect(screen.getAllByText("$0.2500").length).toBeGreaterThan(0));
  expect(screen.getAllByText("25ms").length).toBeGreaterThan(0);
  expect(screen.getAllByText("$0.1250").length).toBeGreaterThan(0);

  fireEvent.click(screen.getByRole("button", { name: /open logs/i }));
  expect(onLogs).toHaveBeenCalled();
});

test("chat panel sends a message and opens the fetched log panel", async () => {
  const onOpenTrace = vi.fn();
  installFetchMock(async (url, init) => {
    if (!url.endsWith("/api/chat")) {
      throw new Error(`Unexpected fetch: ${url}`);
    }

    expect(init?.method).toBe("POST");
    expect(JSON.parse(String(init?.body))).toMatchObject({
      thread_id: expect.any(String),
      message: "Show the logs",
      selected_trace_id: "trace-42",
      selected_span_id: "span-7",
    });
    return createResponse({
      answer: "Here is the answer",
      trace_id: "trace-42",
      citations: ["trace-a"],
      chart: {
        title: "Calls by day",
        figure: {
          data: [{ type: "bar", x: ["Mon"], y: [3] }],
          layout: { title: { text: "Calls by day" } },
        },
      },
      log_panel: {
        title: "Fetched logs",
        row_count: 1,
        rows: [{ id: "span-1", name: "Logged event" }],
      },
    });
  });

  render(
      React.createElement(TraceChatPanel, {
        onOpenTrace,
        width: 320,
        collapsed: false,
        selectedTraceId: "trace-42",
        selectedSpanId: "span-7",
        onToggleCollapsed: vi.fn(),
        onResizeStart: vi.fn(),
      }),
  );

  fireEvent.change(screen.getByPlaceholderText("Ask about your traces..."), { target: { value: "Show the logs" } });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));

  await screen.findByText("Here is the answer");
  expect(screen.getByText("Calls by day")).toBeVisible();
  expect(screen.getByText("trace-a")).toBeVisible();

  fireEvent.click(screen.getByRole("button", { name: /open chatbot trace trace-42/i }));
  expect(onOpenTrace).toHaveBeenCalledWith("trace-42");

  fireEvent.click(screen.getByRole("button", { name: /^View$/ }));
  const dialog = await screen.findByRole("dialog", { name: /fetched logs/i });
  expect(within(dialog).getByText("Logged event")).toBeVisible();
});
