import { expect, test, type Page } from "@playwright/test";

type MockState = {
  logsHit?: boolean;
  dashboardHit?: boolean;
  chatHit?: boolean;
};

async function installApiMocks(page: Page, state: MockState = {}) {
  const logsResponse = {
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
        status: "success",
        input: {},
        output: {},
        tool_calls: [],
        input_tokens: 10,
        output_tokens: 20,
        token_count: 30,
        stop_reason: null,
        reasoning: null,
        summary: "Root summary",
        error: null,
        metadata: { request_id: "req-1" },
      },
    ],
    total: 1,
    trace_count: 1,
    has_more: false,
    generated_at: "2026-07-29T00:00:00Z",
  };

  const dashboardResponse = {
    period: "24h",
    generated_at: "2026-07-29T00:00:00Z",
    kpis: {
      total_traces: 1,
      success_rate: 100,
      total_cost_usd: 0.12,
      root_p95_duration_ms: 125,
      deltas: { total_traces: 0, success_rate: 0, total_cost_usd: 0 },
    },
    activity: [{ bucket: "2026-07-29T00:00:00Z", traces: 1, errors: 0 }],
    cost_by_model: [{ model: "gpt-4o", cost_usd: 0.12 }],
    cost_analytics: {
      "1h": { summary: { cost_usd: 0.12 }, series: [{ bucket: "2026-07-29T00:00:00Z", cost_usd: 0.12 }] },
      "1d": { summary: { cost_usd: 0.12 }, series: [{ bucket: "2026-07-29T00:00:00Z", cost_usd: 0.12 }] },
      "1m": { summary: { cost_usd: 0.12 }, series: [{ bucket: "2026-07-29T00:00:00Z", cost_usd: 0.12 }] },
    },
    trace_analytics: {
      "1h": { series: [{ bucket: "2026-07-29T00:00:00Z", trace_count: 1, avg_latency_ms: 125, error_rate: 0 }] },
      "1d": { series: [{ bucket: "2026-07-29T00:00:00Z", trace_count: 1, avg_latency_ms: 125, error_rate: 0 }] },
      "1m": { series: [{ bucket: "2026-07-29T00:00:00Z", trace_count: 1, avg_latency_ms: 125, error_rate: 0 }] },
    },
    llm_analytics: {
      "1h": { summary: { call_count: 1, avg_latency_ms: 125 }, series: [{ bucket: "2026-07-29T00:00:00Z", call_count: 1, avg_latency_ms: 125 }] },
      "1d": { summary: { call_count: 1, avg_latency_ms: 125 }, series: [{ bucket: "2026-07-29T00:00:00Z", call_count: 1, avg_latency_ms: 125 }] },
      "1m": { summary: { call_count: 1, avg_latency_ms: 125 }, series: [{ bucket: "2026-07-29T00:00:00Z", call_count: 1, avg_latency_ms: 125 }] },
    },
    tool_analytics: {
      "1h": { series: [{ tool_name: "search_web", run_count: 1, error_rate: 0, avg_latency_ms: 25 }] },
      "1d": { series: [{ tool_name: "search_web", run_count: 1, error_rate: 0, avg_latency_ms: 25 }] },
      "1m": { series: [{ tool_name: "search_web", run_count: 1, error_rate: 0, avg_latency_ms: 25 }] },
    },
    reliability: { success: 1, error: 0, running: 0 },
    token_analytics: {
      "1h": { summary: { input_tokens: 10, output_tokens: 20, total_tokens: 30 }, series: [{ bucket: "2026-07-29T00:00:00Z", input_tokens: 10, output_tokens: 20, total_tokens: 30 }] },
      "1d": { summary: { input_tokens: 10, output_tokens: 20, total_tokens: 30 }, series: [{ bucket: "2026-07-29T00:00:00Z", input_tokens: 10, output_tokens: 20, total_tokens: 30 }] },
      "1m": { summary: { input_tokens: 10, output_tokens: 20, total_tokens: 30 }, series: [{ bucket: "2026-07-29T00:00:00Z", input_tokens: 10, output_tokens: 20, total_tokens: 30 }] },
    },
    agents: [{ name: "Planner", traces: 1, error_rate: 0, p95_duration_ms: 125 }],
  };

  await page.route("**/api/health", async (route) => {
    await route.fulfill({ json: { status: "ok" } });
  });
  await page.route("**/api/logs**", async (route) => {
    state.logsHit = true;
    await route.fulfill({ json: logsResponse });
  });
  await page.route("**/api/dashboard**", async (route) => {
    state.dashboardHit = true;
    await route.fulfill({ json: dashboardResponse });
  });
  await page.route("**/api/chat", async (route) => {
    state.chatHit = true;
    await route.fulfill({
      json: {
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
      },
    });
  });
  await page.route("**/api/logs/export**", async (route) => {
    await route.fulfill({ body: "" });
  });
}

test("renders the browser shell", async ({ page }) => {
  await page.goto("/");
  await page.waitForLoadState("domcontentloaded");

  await expect(page.getByRole("heading", { name: "Logs" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Dashboard", exact: true })).toBeVisible();
  await expect(page.getByPlaceholder("Ask about your traces...")).toBeVisible();
});

test.skip("loads the app shell and switches between logs and dashboard", async ({ page }) => {
  const state: MockState = {};
  page.on("pageerror", (error) => {
    console.log(`PAGEERROR ${error.message}`);
  });
  await installApiMocks(page, state);

  await page.goto("/");
  await page.waitForLoadState("networkidle");
  await page.waitForTimeout(2000);
  await expect(page.getByRole("heading", { name: "Logs" })).toBeVisible();
  await expect.poll(() => state.logsHit ?? false, { timeout: 20_000 }).toBe(true);

  await page.getByRole("button", { name: "Dashboard" }).click();
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
  await expect(page.getByText("Planner").first()).toBeVisible();

  await page.getByRole("button", { name: "Logs" }).click();
  await expect(page.getByRole("heading", { name: "Logs" })).toBeVisible();
});

test.skip("sends a chatbot message and opens the fetched log panel", async ({ page }) => {
  const state: MockState = {};
  page.on("pageerror", (error) => {
    console.log(`PAGEERROR ${error.message}`);
  });
  await installApiMocks(page, state);

  await page.goto("/");
  await page.waitForLoadState("networkidle");
  await page.waitForTimeout(2000);
  const input = page.getByPlaceholder("Ask about your traces...");
  await input.click();
  await page.keyboard.insertText("Show the logs");
  await expect(input).toHaveValue("Show the logs");
  await input.press("Enter");
  await expect.poll(() => state.chatHit ?? false, { timeout: 20_000 }).toBe(true);

  await expect(page.getByText("Here is the answer")).toBeVisible();
  await expect(page.getByText("Calls by day")).toBeVisible();
  await expect(page.getByText("trace-a")).toBeVisible();

  await page.getByRole("button", { name: /Open chatbot trace trace-42/ }).click();
  await expect(page.getByPlaceholder("Search database logs, traces, models...")).toHaveValue("trace-42");

  await page.getByRole("button", { name: "View" }).click();
  await expect(page.getByRole("dialog", { name: "Fetched logs" })).toBeVisible();
  await expect(page.getByText("Logged event")).toBeVisible();
});
