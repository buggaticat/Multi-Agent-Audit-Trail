# Testing

This repository currently focuses on unit, integration, contract, smoke, component, and browser smoke coverage.
Load, performance, and stress testing are intentionally out of the active test set for now.

## Quick Commands

- `python -m pytest -q` runs the full backend test suite.
- `corepack pnpm --filter @audit-trail/web test` runs the web unit and component tests.
- `corepack pnpm --filter @audit-trail/web test:e2e` runs the browser test suite.
- `corepack pnpm --filter @audit-trail/web typecheck` runs the web TypeScript check.
- `corepack pnpm --filter @audit-trail/web build` verifies the Next.js app builds.

## What We Test

### Backend Smoke

Path: [`tests/smoke`](./tests/smoke)

Purpose:
- Prove the backend boots.
- Confirm the public app title, version, health endpoint, and core API routes exist.

Current coverage:
- `health()` returns `{"status": "ok"}`.
- The OpenAPI schema exposes `/health`, `/api/ingest`, `/api/chat/query`, `/api/chat/history`, `/api/logs`, and `/api/dashboard`.

### Backend Unit

Path: [`tests/unit`](./tests/unit)

Purpose:
- Exercise small pieces of logic in isolation.

Current coverage:
- OpenAI and Anthropic wrapper interception.
- Dev wrapper interception for LangChain runnable calls.
- SQL safety and read-only query enforcement.
- Redaction and sanitization helpers.
- Dev chatbot interceptor trace behavior.
- Chart generation contract and output shape.

### Backend Integration

Path: [`tests/integration`](./tests/integration)

Purpose:
- Verify multiple backend modules work together with realistic data and storage.

Current coverage:
- SQL execution against scoped log views.
- Chatbot graph execution with tools and memory.
- Checkpointed thread history and thread forking.
- Concurrent tool execution inside the graph.
- Observability API aggregation, project scoping, ordering, and redaction.
- Multi-agent orchestration and streaming trace propagation.

### Backend Contracts

Path: [`tests/contracts`](./tests/contracts)

Purpose:
- Protect the request and routing rules the UI and backend depend on.

Current coverage:
- Chart request schema accepts explicit axes.
- Chat request validation rejects blank messages.
- Thread IDs are namespaced by project.
- Log-panel intent detection stays stable.

### Web Unit

Path: [`apps/web/tests/unit`](./apps/web/tests/unit)

Purpose:
- Test pure frontend helper logic without the browser.

Current coverage:
- Cost formatting.
- Duration formatting.
- Delta formatting.
- Cell formatting.
- UTC timestamp parsing.
- API error extraction.
- Waterfall span ordering.

### Web Integration

Path: [`apps/web/tests/integration`](./apps/web/tests/integration)

Purpose:
- Verify the Next.js route layer forwards requests correctly.

Current coverage:
- Backend URL resolution.
- Project ID resolution.
- Response forwarding.
- Backend-unavailable fallback behavior.
- Health route proxying.
- Logs and dashboard route project scoping.
- Chat query and history forwarding with auth headers.
- Validation errors before backend calls.

### Web Component

Path: [`apps/web/tests/component`](./apps/web/tests/component)

Purpose:
- Exercise UI components with mocked data and callbacks.

Current coverage:
- Sidebar state and navigation.
- Topbar connection state.
- Logs view rendering and span selection.
- Dashboard view rendering.
- Chat panel message send flow.
- Export menu behavior.

### Browser E2E

Path: [`tests/e2e`](./tests/e2e)

Purpose:
- Check the app shell in a real browser.

Current coverage:
- The browser shell renders.

Current limitation:
- The interactive browser flows are scaffolded but currently skipped.
- They are present as a starting point for later end-to-end expansion, but they are not yet part of the passing suite.

## What We Are Not Testing Here

- Load testing.
- Performance benchmarking.
- Stress testing.

Those can be added later as separate jobs or a separate CI stage if the project needs them again.

## Suggested CI Layout

- Pull requests: backend tests, web unit tests, web component tests, web integration tests, contracts, smoke checks, and build/typecheck.
- Merge to `main`: the same checks plus deploy and post-deploy smoke verification.
- Nightly: broader browser coverage if the skipped E2E flows are enabled later.

## Notes

- The test suite is intentionally split so wrapper/dev interception logic stays isolated from app-level integration checks.
- The browser tests are set up to run against the built app, but the interactive scenarios still need a bit more work before they should be trusted as passing gates.
