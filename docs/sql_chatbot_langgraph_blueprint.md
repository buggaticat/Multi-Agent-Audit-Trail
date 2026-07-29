# SQL Chatbot Blueprint For AuditAgent

This document maps your goals to concrete files, functions, and build steps for this repo.

## Goals

The chatbot should:

1. Query the database from natural language and answer in natural language.
2. Generate Plotly graphs from database results.
3. Explain logs and answer higher-level questions by combining SQL lookups with reasoning.
4. Return raw logs to the frontend so the UI can open a floating log window and export it.
5. Prevent sensitive data from reaching the LLM.
6. Use a read-only database account.
7. Maintain conversational memory.

## Recommended Architecture

Use a two-layer design:

- Layer 1: deterministic tools for SQL, charts, and log export.
- Layer 2: a LangGraph agent that decides which tool(s) to call and turns outputs into user-facing responses.

Do not give the LLM direct unrestricted database access. Instead:

- The LLM sees schema summaries and sanitized tool outputs.
- SQL execution happens in your backend with validation and read-only credentials.
- Sensitive fields are removed before tool results are returned to the model.

## Repo Layout

Add these files:

- `backend/chatbot/config.py`
- `backend/chatbot/state.py`
- `backend/chatbot/security.py`
- `backend/chatbot/memory.py`
- `backend/chatbot/sql_tools.py`
- `backend/chatbot/chart_tools.py`
- `backend/chatbot/schemas.py`
- `backend/chatbot/graph.py`
- `backend/chatbot/api.py`

The production implementation now lives in the equivalent `agent/`, `api/`, `charts/`, `db/`, and
`security/` subpackages under `backend/chatbot`.

## Data Safety Rules

### 1. Read-only database user

Create a dedicated DB user for the chatbot with:

- `SELECT` only
- access only to approved tables/views
- no `INSERT`, `UPDATE`, `DELETE`, `ALTER`, `DROP`, `CREATE`

Best practice: expose views instead of base tables.

Examples:

- `llm_traces_view`
- `llm_spans_view`
- `llm_span_metrics_view`

Those views should exclude or mask:

- full prompt bodies if they contain secrets
- API keys
- auth headers
- tokens/cookies
- PII fields
- attachments or raw payload blobs unless explicitly needed

### 2. Never pass raw sensitive columns to the LLM

The safe flow is:

1. User asks a question.
2. Agent chooses a tool.
3. Tool executes SQL against allowlisted views.
4. Tool sanitizes rows.
5. Tool returns only the minimum needed fields to the model.

### 3. SQL guardrails

Before executing generated SQL:

- reject non-`SELECT` queries
- reject multiple statements
- reject comments if you want stricter parsing
- reject access to non-allowlisted tables
- enforce a row limit
- optionally add a timeout

## Suggested Database Views

Build views the chatbot can safely query. For your current schema:

### `llm_traces_view`

Columns:

- `id`
- `project_id`
- `name`
- `root_span_id`
- `model`
- `started_at`
- `ended_at`
- `total_tokens`
- `total_cost_usd`
- `status`

### `llm_spans_view`

Columns:

- `id`
- `trace_id`
- `parent_span_id`
- `root_span_id`
- `agent_name`
- `event_type`
- `timestamp`
- `duration_ms`
- `reasoning`
- `error`
- `metadata`
- `input_tokens`
- `output_tokens`
- `token_count`
- `cost_usd`
- `stop_reason`

Important:

- Exclude `input` and `output` at first.
- If you later need prompt/response inspection, expose a sanitized derived view such as `llm_spans_redacted_view`.

## Agent Capabilities

Use separate tools instead of one giant SQL tool.

### Tool 1: `run_sql_query`

Purpose:

- answer metric and lookup questions
- return tabular rows plus a compact summary

Typical questions:

- "Which tool was called most often today?"
- "Show traces with errors in the last 24 hours."

### Tool 2: `generate_chart`

Purpose:

- run a safe query
- convert results into Plotly JSON
- return chart spec plus a short explanation

Typical questions:

- "Plot daily tool call counts for the last 7 days."
- "Show cost by model as a bar chart."

### Tool 3: `fetch_log_records`

Purpose:

- retrieve logs or spans for frontend display
- return export-ready payload
- optionally include CSV text or JSON bytes later

Typical questions:

- "Show me the logs for trace abc."
- "Open the last 50 web search tool calls."

### Tool 4: `describe_schema`

Purpose:

- give the agent a stable schema reference
- reduce hallucination

### Tool 5: `answer_from_metadata`

Purpose:

- deterministic helper for domain-specific explanations
- for example, aggregate spans by `event_type`, `agent_name`, or `metadata`

This is especially useful for "why" questions where the answer is inferred from patterns instead of a single row.

## LangGraph Flow

Recommended nodes:

1. `classify_request`
2. `plan_step`
3. `tool_router`
4. `sql_node`
5. `chart_node`
6. `logs_node`
7. `respond_node`

### Request classification

Classify each user message into one of:

- `analysis`
- `chart`
- `log_export`
- `schema_help`
- `general_qa`

### Example control flow

1. User asks: "Why is web search tool called so frequently?"
2. Graph classifies as `analysis`.
3. Planner decides to inspect:
   - counts by `event_type`
   - counts by span name
   - recent traces containing `web_search`
   - nearby parent/root spans
4. SQL tool executes several safe read-only queries.
5. Respond node synthesizes:
   - frequency trends
   - likely causes
   - caveats if evidence is incomplete

The important part is that the agent is allowed to do intermediate queries before answering.

## Conversational Memory

Use LangGraph checkpointers for graph state and store a lightweight summary separately.

Recommended memory split:

- short-term memory: recent turns in LangGraph thread state
- long-term memory: summarized conversation context in DB

Store:

- `thread_id`
- `project_id`
- `user_id` if applicable
- `messages_json`
- `summary_text`
- `last_selected_trace_id`
- `last_selected_span_id`
- `created_at`
- `updated_at`

Memory should store references and summaries, not raw sensitive logs.

## Frontend/Backend Contract

The frontend chat should call a backend API and receive structured responses.

Suggested response shape:

```json
{
  "answer": "Natural language reply",
  "chart": {
    "data": [],
    "layout": {}
  },
  "log_panel": {
    "title": "Recent web search calls",
    "format": "json",
    "rows": []
  },
  "citations": [
    "Queried llm_spans_view for the last 24 hours"
  ]
}
```

Then `apps/web/app/page.tsx` can:

- render `answer` in chat
- render `chart` with Plotly
- open a floating modal/window if `log_panel` is present
- allow export to JSON or CSV

## Next.js Integration

The browser calls server-side Next.js route handlers, which inject the configured project ID and keep the
shared chatbot credential out of client JavaScript:

1. `apps/web/app/api/chat/route.ts` forwards chat requests to `POST /api/chat/query`.
2. React state keeps immediate conversation history and selected span context.
3. `apps/web/app/api/logs/route.ts` and `dashboard/route.ts` return project-scoped database records.
4. The log explorer renders returned rows and offers JSON exports.

## Function-by-Function Build Guide

### `backend/chatbot/security/masking.py`

Implement:

- `sanitize_for_llm(obj: Any) -> Any`
- `validate_read_only_sql(sql: str, allowed_relations: set[str]) -> None`
- `enforce_result_limit(sql: str, default_limit: int, max_limit: int) -> str`

Responsibilities:

- redact sensitive keys recursively
- reject dangerous SQL
- cap row count

### `backend/chatbot/agent/tools.py`

Implement:

- `get_schema_description() -> str`
- `run_sql_query(project_id: str, sql: str, purpose: str) -> dict`
- `execute_sql(project_id: str, sql: str, params: dict | None = None) -> list[dict]`
- `fetch_log_records(project_id: str, request: LogPanelRequest) -> dict`

Responsibilities:

- generate or accept SQL
- validate SQL
- execute with read-only engine/session
- sanitize rows
- return compact structured data

### `backend/chatbot/charts/generator.py`

Implement:

- `generate_chart(project_id: str, request: ChartRequest) -> dict`
- `build_plotly_figure(rows: list[dict], chart_type: str, x: str, y: str, color: str | None = None) -> dict`

Responsibilities:

- run safe SQL
- validate expected columns
- serialize Plotly figure with `fig.to_plotly_json()`

### Conversation memory

The implementation uses a LangGraph `SqliteSaver` checkpointer. The API hashes `project_id` together with the
client thread ID, preventing checkpoint collisions between projects.

Responsibilities:

- maintain conversation state
- summarize old messages when the thread grows

### `backend/chatbot/agent/graph.py`

Implement:

- `build_chat_graph()`
- graph nodes: `agent`, `tools`, and `tool_limit`

Responsibilities:

- orchestrate intermediate reasoning and tool use
- keep deterministic tool outputs separate from final response generation

### `backend/chatbot/api/routes.py`

Implement:

- `POST /api/chat/query`
- `POST /api/chat/export`
- optionally `GET /api/chat/schema`

Responsibilities:

- validate input
- call LangGraph
- return answer, chart JSON, and log panel payload

## How To Handle "Why" Questions

Questions like "Why is web search tool called so frequently?" should not be answered by one query.

Use a mini-investigation pattern:

1. measure frequency over time
2. identify traces/agents that trigger it
3. inspect surrounding parent/root spans
4. compare with other tools
5. summarize likely causes with confidence wording

Example evidence SQL:

- count `event_type = 'tool'` by name
- count spans where metadata contains a specific tool name
- find root traces associated with repeated tool calls
- compare web-search-heavy traces against average traces

Then answer like:

- "It appears frequent mainly in orchestrator traces that call search after low-confidence model turns."
- "This is an inference from trace patterns, not an explicit field in the data."

## Recommended Build Order

1. Create safe SQL views.
2. Create a read-only DB user and separate chatbot DB URL.
3. Implement `security.py`.
4. Implement `sql_tools.py` and test it without any LLM.
5. Implement `chart_tools.py`.
6. Implement `api.py` contracts.
7. Implement `graph.py`.
8. Wire `apps/web/app/page.tsx` to the API.
9. Add memory persistence.
10. Add export support.

## Historical implementation notes

The original scaffold had these inconsistencies; the chatbot implementation and API wiring now address them:

- `database/db_models.py` uses `timestamp`; the observability API exposes it as `started_at`.
- The ingestion payload is mapped explicitly to the current database model fields.
- `backend/main.py` originally lacked a FastAPI entry point.
- The original Streamlit frontend used mock logs and replies; it has been replaced by the database-backed Next.js UI.

No frontend fixture log data remains in the active application.

## Optional Additions

Add later if needed:

- `sqlglot` for SQL parsing and validation
- `plotly` for charts
- `langchain-openai` or another model provider adapter
- a dedicated `chat_threads` and `chat_messages` table
- a `materialized view` for heavy aggregations

## Minimal End-To-End Definition Of Done

You are done when:

1. the chatbot can answer safe SQL questions from approved views
2. it can return Plotly JSON for chart questions
3. it can return exportable log payloads for UI rendering
4. it never exposes sensitive columns to the LLM
5. its DB credential is read-only
6. it remembers prior turns in the same thread
