# Audit Trail Agent Webapp Plan

## Goal

Build a production TypeScript webapp with a persistent sidebar: **Logs**
(default) for investigation and **Dashboard** for cross-filtered analytics.
The existing Streamlit app is prototype/reference material only; replace it
with a browser client and TypeScript services.

## Technology stack and tools

| Area | Technology | Use |
| --- | --- | --- |
| Monorepo/tooling | TypeScript, pnpm workspaces, Turborepo | Create `apps/web`, `apps/api`, `apps/worker`, and shared `packages/*`; enforce one lockfile and shared TS config. |
| Web UI | Next.js (React + TypeScript) | Build the authenticated app-router client with server-rendered shell/routes and client components for interactive charts, filters, and selection state. |
| Design system | Tailwind CSS, Radix UI/shadcn/ui, Lucide | Implement accessible sidebar, menus, dialogs, tabs, tables, and responsive panels without bespoke component primitives. |
| Client data/state | TanStack Query, TanStack Router search params, Zod | Cache API results, cancel stale requests, serialize filter state in URLs, and validate client-side request data. |
| High-volume logs | TanStack Virtual | Virtualize the waterfall rows and use cursor pagination; render only visible rows, not thousands of DOM nodes. |
| Charts | Apache ECharts + `echarts-for-react` | Implement time series, bars, distributions, heatmaps, treemaps, scatter, and Sankey; use custom series for the critical-path timeline and emit typed click events. |
| API | NestJS + Fastify + TypeScript | Implement REST endpoints/modules for logs, traces, filters, aggregates, ingestion, authorization, and chat; generate OpenAPI. |
| Validation/contracts | Zod + `zod-to-openapi` | Share request/response/filter schemas between web/API/worker packages and reject invalid filters/cursors at the boundary. |
| Data | PostgreSQL 16+, Drizzle ORM + SQL | Use Drizzle for schema/CRUD and parameterized SQL/CTEs/window functions for analytics; use `postgres.js` or node-postgres driver. |
| Migrations | Drizzle Kit | Version schema/index changes; test migrations on blank and existing fixture databases. |
| Async ingestion | BullMQ + Redis, Node.js worker | Validate/receipt batches in the API, queue projection and hash verification, and expose lag/retry/dead-letter status. |
| Chat | LangGraph.js + OpenAI Node SDK | Use typed, redacted log/aggregate tools; retain citations and enforce project authorization in tool calls. |
| Tests | Vitest, Supertest, Playwright, Testcontainers | Unit-test formulas; integration-test API/Postgres/Redis; exercise full browser workflows and accessibility. |
| Quality/ops | ESLint, Prettier, TypeScript strict mode, OpenTelemetry | Run lint/type/test in CI and instrument web/API/worker/database calls. |

## Implementation rules

1. Store/query timestamps in UTC and render using the selected time zone.
2. React pages/components never issue SQL/ORM queries; typed API clients do.
3. Redact payloads server-side before UI, downloads, logs, or chatbot context.
4. Every view has loading, empty, and error states. Missing data is not zero.
5. Every chart has a definition, table/CSV alternative, and matching-Logs link.
6. For every task: create fixtures, write unit/API tests, then wire the UI.

## Senior engineering recommendations

The dashboard scope is strong, but a reliable multi-agent logging product needs
several platform concerns promoted to first-class requirements. Deliver the
items below before investing in the most advanced visualizations.

| Priority | Recommendation | How to implement | Success criteria |
| --- | --- | --- | --- |
| P0 | Tenant isolation and authorization | Add organization/project membership, roles, and server-side authorization middleware. Scope every query, download, chatbot tool, cursor, and cache key by authorized project IDs; never accept project access merely because an ID was supplied by the client. | Cross-project API, shared-link, cache, export, and chatbot tests all return no unauthorized trace/span data. |
| P0 | OpenTelemetry-compatible trace context | Standardize `trace_id`, `span_id`, `parent_span_id`, trace flags, and W3C `traceparent` propagation in SDKs and agent/tool boundaries. Keep product-specific fields in attributes. | A workflow crossing agent, LLM, queue, and tool boundaries retains one trace and valid parentage without application-specific adapters. |
| P0 | Immutable raw-event ledger | Store the original canonical event envelope plus an ingestion receipt (`event_id`, source, received_at, schema version, checksum) before projection into query tables. Treat corrections as append-only revisions. | Reprocessing the raw ledger rebuilds projections deterministically; original evidence and correction history remain available. |
| P0 | Ordering, clock skew, and late events | Use `occurred_at`, `received_at`, and `sequence_number` where SDKs can provide it. Mark late/out-of-order spans and use a configurable watermark when finalizing aggregates/traces. | Delayed and clock-skewed fixture events preserve a correct tree/timeline and are reported as late rather than silently misordered. |
| P0 | Idempotency and delivery contract | Require stable event IDs, support at-least-once delivery, return per-event acceptance/rejection results, and add a dead-letter/replay path for invalid or transiently failed batches. | Replaying a batch never changes totals; rejected events are inspectable, repairable, and replayable. |
| P0 | Security and secrets | Encrypt data in transit/at rest, use a managed secret store, define field-level redaction policies before ingestion, audit access/exports, and set payload-size/content-type limits. | Security tests verify secret masking and authorization; oversized or disallowed payloads are safely rejected with audit records. |
| P1 | Retention, deletion, and data lifecycle | Define raw-event, projected-metric, and payload retention separately; support legal hold, project deletion, TTL/partitioning, and privacy deletion for hashed user/session IDs. | A retention job removes only expired eligible data, preserves held records, and leaves aggregate/audit status explainable. |
| P1 | Ingestion architecture and backpressure | Keep the request path short: validate/receipt event, enqueue, then project asynchronously. Start with a database-backed queue only if load is modest; adopt a durable broker such as Kafka/Redpanda/SQS when throughput/replay needs require it. | Load test at target events/sec shows bounded API latency, visible queue lag, no silent drops, and safe recovery after worker restart. |
| P1 | Observability of the observability system | Instrument API, ingest workers, queue, database, chat tools, and migrations. Publish ingest rate, rejection rate, lag, projection failures, query latency, and redaction failures. | An operator can diagnose missing logs from system metrics/traces without relying on the customer dashboard alone. |
| P1 | Cost/cardinality controls | Enforce quotas and limits per project: event rate, payload bytes, unique attribute keys, high-cardinality values, chat/export concurrency, and dashboard query cost. | A noisy tenant cannot degrade another tenant; limit events are visible and actionable. |
| P2 | Metric semantics/versioning | Publish a metric dictionary with formulas, null behavior, version, source fields, and denominator. Version metric changes and annotate dashboards/backfills. | A historical dashboard result can be reproduced with its metric and schema versions. |
| P2 | SLOs and incident readiness | Define SLOs for ingestion acceptance, event-to-search latency, dashboard latency, data-loss rate, and hash-verification completion. Add alerts, runbooks, backups, restore drills, and migration rollback steps. | Synthetic checks and a restore drill pass; on-call can follow a runbook for delayed ingestion or corrupted projections. |

## Architecture

```text
Sidebar
|- Logs (default): filters -> scrollable nested waterfall (80%) -> details (20%)
|                  -> contextual chatbot (right)
`- Dashboard: shared filters -> KPIs -> analytics -> audit/data quality
```

## Phase 0 - Foundations and contracts

| Task | Detailed instructions | Success criteria |
| --- | --- | --- |
| P0.1 Typed contract | Define shared Zod schemas for `FilterState`, cursor/page, span/trace detail, metric, and chart responses. Generate OpenAPI, implement NestJS modules/controllers, and keep Drizzle/SQL in repositories. | All browser data flows through typed API clients; invalid enum/date/cursor yields 4xx; no SQL/Drizzle import appears in `apps/web`. |
| P0.2 Shared state | Include project, UTC range, display zone, agents, models, event/status/tool types, grouping, selected comparisons, direct/inclusive, and prior-period flag. Serialize it to URL and session state. | Refresh/shared URL produces identical matching IDs in Logs and Dashboard. |
| P0.3 Utilities | Implement pure range/bucket/previous-period/percentile/formatting/redaction functions. | Tests cover DST, date boundaries, nulls, P50/P95, and secret redaction. |
| P0.4 Performance | Add Drizzle migrations/indexes for project/time, trace/time, parent, agent, model, type, and status. Profile with `EXPLAIN ANALYZE`. | 100-row keyset page uses index scan and meets target <500 ms on 100k seeded spans. |
| P0.5 Fixtures | Create deterministic nested, parallel, error, running, cancelled, max-token, duplicate, orphan, and 10k-span data. | Every case has a stable test ID and seeds reproducibly. |
| P0.6 Security/tenancy | Add organization/project/user role models and authorization middleware before exposing read endpoints or chatbot tools. | Authorization tests prove no query, export, cache, or chat response leaks data across projects. |
| P0.7 Event ledger/context | Define an OpenTelemetry-compatible envelope, raw append-only receipt table, canonical serialization/checksum, `occurred_at`/`received_at`, and idempotency event ID. | A reprojected ledger reproduces query tables; delayed/replayed events do not alter totals or hierarchy incorrectly. |

## Phase 1 - Logs workspace

### Required layout

- Preserve Logs/Dashboard in sidebar; Logs is default.
- Desktop: wide explorer plus fixed right chat; narrow screens stack chat below.
- Bound waterfall to about 80% and details to about 20% of usable explorer
  height so thousands of logs do not lengthen the page.

| Task | Detailed instructions | Success criteria |
| --- | --- | --- |
| P1.1 Shell | Build reusable React page-shell/filter/panel components. Use CSS Grid/Flex plus viewport-aware sizing, URL search params for shareable filters, and local client state only for transient selection. | Logs default route; 80/20 panels remain bounded with 10k rows. |
| P1.2 Query/pagination | Implement `GET /api/logs` with opaque `(timestamp,id)` keyset cursor, max 100 rows, trace-aware ordering, and search for ID/name/model/agent/tool. Add controlled Load more. | Paging through 10k records has no duplicates/gaps; no response exceeds 100 rows; selection persists. |
| P1.3 Waterfall tree | Group by expandable root trace. Sort siblings by timestamp/id; calculate depth, parent ID, and sibling ordinal. Indent children and index tool calls. | Fixture `agent -> tool[1] -> child`, `tool[2]` has parent outermost and distinct indexed tool rows. |
| P1.4 Timeline | Add complete-trace API, derive lanes/end times/overlap/critical path, and render an Apache ECharts custom-series timeline linked to list selection. | Parallel spans overlap; calculated critical path matches DAG test; bar click selects matching span. |
| P1.5 Details | Fetch selected span; render IDs, hierarchy, times, status, model/tool, token/cost, errors, hash result, and redacted payload tabs. | Details match fixture without resetting list scroll; no secret appears. |
| P1.6 Drill-down actions | Implement View full trace, copy IDs, timeline, and similar-trace filters (workflow/agent/model/outcome). | Every action works and preserves prior filter state. |
| P1.7 Chat | Send active filter and selected IDs to existing chatbot; expose only redacted approved records/aggregates; validate response panels. | Selected error context reaches chat; redactions hold in API, UI, downloads, logs, and prompt capture. |

## Phase 2 - Dashboard shell and interactions

| Task | Detailed instructions | Success criteria |
| --- | --- | --- |
| P2.1 Global filters | Build reusable bar: 1h/24h/7d/30d/custom, auto bucket, zone, agent/model/event/status/tool selectors, and previous-period toggle. Load options through APIs. | Every control works and restores exactly from URL; custom dates honor display zone. |
| P2.2 Comparison | Support Overall, group by agent/model/tool, and selected groups. Cap to top N + Other. | Compatible charts share grouping and never show unbounded legends. |
| P2.3 Cross-filter | Attach dimension/value in ECharts series data; convert click events to visible filter chips; merge deterministically; add clear/reset and matching Logs link. | Clicking time/model/agent/tool updates compatible widgets; Logs gets identical scope. |
| P2.4 Attribution | Use recursive CTE/tree traversal for direct versus inclusive agent metrics and label all affected charts. | Tests prove direct parent cost excludes children and inclusive includes each descendant once. |

## Phase 3 - Dashboard analytics

Every widget is a reusable aggregate API with current/previous period,
loading/empty/error states, downloadable rows, and cross-filter support.

| Work package | Detailed instructions | Success criteria |
| --- | --- | --- |
| P3.1 KPI cards | Implement traces, completion rate, trace/span error rate, LLM cost, input/output tokens, root p50/p95, tools/trace, cost/success, active agents, running traces. Add sparklines/configurable alerts. | Hand-calculated fixture values match; terminal denominator/root duration are correct; alerts only occur at thresholds. |
| P3.2 Activity | Implement throughput, token split + total/cost overlay, cost trend, concurrency, weekday-hour heatmap, and event mix. | Buckets reconcile to raw data; token tooltip has trace count/average/median/P95; all charts drill to Logs. |
| P3.3 Token efficiency | Implement token distribution P50/P95/P99, tokens/success, output/input, Pareto, context depth, and incomplete/stop-reason trends. Use capability flags for optional fields. | Percentiles/Pareto match tests; unavailable data says `Data not collected`. |
| P3.4 Cost | Add model/agent ranks, agent-model-event composition, distribution, cost-vs-outcome, budget/forecast, and anomaly baseline. | Total equals LLM `cost_usd`; estimates are labelled and drill to source logs. |
| P3.5 Latency | Add root percentile trend/distribution, type/model comparison, tool leaderboard, critical path, and latency-vs-load. | UX metrics use root duration; leaderboard provides calls/P50/P95/P99/timeout/error; critical path is tested. |
| P3.6 Tools | Add rate, frequency, outcome, latency, indirect-cost, sequence Sankey, repeated-call detector, and agent-tool heatmap. | Minimum volume prevents one-off errors ranking first; repeated input-hash fixture is found; all points drill down. |
| P3.7 Reliability | Add trace/span error trends, normalized errors, waterfall, dimension table, stop reasons, burst flags, and matching Logs links. | Dynamic errors group correctly; seeded errors appear in correct metrics and Logs scope. |

## Phase 4 - Multi-agent investigation and audit

| Task | Detailed instructions | Success criteria |
| --- | --- | --- |
| P4.1 Agent comparison | Build table (participation, cost, tokens, cost/success, P50/P95, error, tools/trace, completion contribution), bars, small-N radar, scatter, handoff Sankey, timeline, heatmap, decomposition. | Values reconcile to attribution API; parent-child fixture produces expected handoff/timeline. |
| P4.2 Trace investigation | Reuse Logs timeline; add cost/token allocation, retries, stop reasons, integrity, redacted raw data, and similar-trace matching. | From dashboard, user identifies critical path/error/retry then returns to exact prior scope. |
| P4.3 Data quality | Collapsed section: valid/broken hash chains, missing predecessor, duplicate attempts, lag/late spans, missing fields, completeness, orphans, stale running, retention. | Every seeded anomaly increments correct metric and opens matching Logs. |

## Phase 5 - Ingestion/schema evolution

Add nullable, versioned fields: `ended_at`, span status, tool name/provider/
version/input hash/retry, workflow/version, environment/deployment/git SHA,
privacy-safe user/session/route, quality outcome, cache/retrieval/queue/TTFT/
generation/network times, prompt/config, detailed tokens, budgets, and stable
agent/parent-agent identity. Keep vendor-specific long-tail fields in metadata.

| Task | Detailed instructions | Success criteria |
| --- | --- | --- |
| P5.1 Migration | Add Drizzle migrations with nullable columns/justified indexes; backfill only derivable values. | Migration tests pass; old events read correctly and unknown values remain null. |
| P5.2 Versioned ingestion | Version payloads, validate fields, make span ingest idempotent, and record duplicate attempts. | Replays do not double-count metrics; duplicate attempts are observable. |
| P5.3 Rollout | Update SDK/ingest/docs/fixtures/capability flags one field group at a time. | Each new visual has ingest-to-chart fixture coverage; optional omissions are safe. |
| P5.4 Lifecycle and operations | Add retention/hold/delete policies, ingestion queue/worker monitoring, rate/cardinality limits, SLO alerts, backups, and restore/runbook tests. | Target-load test has no silent loss; retention/hold tests pass; restore and delayed-ingestion drills are documented and successful. |

## Completion gates

All task success criteria must pass in CI, plus: 10k spans stay within a bounded
scrollable viewport; nesting/tool indexing/parallel overlap are correct;
details use redacted data; all cross-filters and matching-Logs links preserve
scope; tests cover time zones, previous periods, denominators, root latency,
percentiles, and direct/inclusive cost; accessibility covers keyboard, labels,
contrast, and non-colour status; security tests cover UI/API/download/log/chat
redaction.

## Delivery order

1. Phase 0 foundations, tenancy, OpenTelemetry context, raw ledger, and fixtures.
2. Phase 1 usable Logs investigation flow.
3. Phase 2 filters/cross-filter plus Phase 3 KPIs/activity/cost core.
4. Remaining Phase 3 and Phase 4.
5. Phase 5 incremental schema features, retention, ingestion hardening, and SLOs.
