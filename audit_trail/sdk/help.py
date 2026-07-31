"""Human-readable help text for the Audit Trail SDK."""

from __future__ import annotations

from textwrap import dedent


SDK_HELP_TEXT = dedent(
    """
    Audit Trail SDK

    Purpose:
      Wrap supported AI clients so model calls are intercepted and written
      through the existing backend/database flow.
      Read dashboard and log metrics directly from the configured database
      using the same payloads that power the web app.

    Public entrypoints from `audit_trail`:
      `wrap(client, tracer=None, cost_calculator=None, provider=None, metadata=None, model=None) -> Any`
          Inputs:
            `client`: Supported OpenAI or Anthropic client instance. The
              wrapper mutates this object in place.
            `tracer`: Optional `Tracer` instance to use for span creation and
              logging. Defaults to the package singleton.
            `cost_calculator`: Optional callable that receives provider/model
              usage data and returns a float cost, or `None` to use the built-
              in provider-specific estimator.
            `provider`: Optional provider override. Use `openai` or
              `anthropic` to force detection. When omitted, the wrapper
              infers the provider from the client type.
            `metadata`: Optional wrapper metadata accepted for compatibility
              with the backend implementation.
            `model`: Optional model label accepted for compatibility with the
              backend implementation.
          Returns:
            The same client object, instrumented in place. The wrapped client
            gets `client.auditagent` attached with the tracer, multi-agent
            logger, and resolved provider. If the client is already wrapped,
            the existing object is returned unchanged.

      `AuditAgentClientContext`
          Dataclass attached to wrapped clients as `client.auditagent`.
          Fields:
            `tracer`: Shared `Tracer` instance used for span creation.
            `multi_agent`: Shared `MultiAgentLogger` used for orchestration
              turns and agent handoffs.
            `provider`: Resolved provider name, either `openai` or
              `anthropic`.

      `init_db(database_url=None, database_path=None) -> str`
          Inputs:
            `database_url`: Explicit SQLAlchemy database URL. When provided,
              it wins over `database_path`.
            `database_path`: Local SQLite file path shortcut. It is converted
              into a `sqlite:///...` URL when `database_url` is omitted.
          Returns:
            The resolved database URL after the tables are created or
            migrated. The current bootstrap also applies the local
            `spans.tool_calls` schema compatibility fix when needed.

      `AuditTrailDashboardClient(database_url=None, database_path=None, project_id=None)`
          Inputs:
            `database_url`: Explicit database URL. If omitted, the client
              falls back to `DATABASE_URL` or `sqlite:///./audit_trail.db`.
            `database_path`: SQLite file path shortcut. Used only when
              `database_url` is not set.
            `project_id`: Default project id for reads. If omitted, the client
              falls back to `AUDIT_TRAIL_PROJECT_ID` or `default`.
          Returns:
            A dashboard client that reads from the configured database.

    Client methods:
      `close() -> None`
          Inputs:
            None.
          Returns:
            `None`. The current implementation is a no-op because each read
            opens a short-lived session.

      `__enter__() -> AuditTrailDashboardClient`
          Inputs:
            None.
          Returns:
            The client itself so it can be used in a `with` block.

      `__exit__(*exc) -> None`
          Inputs:
            The standard context-manager exception triple:
            `exc_type`, `exc`, and `traceback`.
          Returns:
            `None` after calling `close()`.

      `dashboard(*, period="24h", project_id=None) -> dict[str, Any]`
          Inputs:
            `period`: Dashboard period. The typed SDK surface uses `24h`,
              `7d`, or `30d`.
            `project_id`: Optional project override. Defaults to the client
              project id.
          Returns:
            The full dashboard payload described in the payload shapes section
            below.

      `kpis(*, period="24h", project_id=None) -> dict[str, Any]`
          Inputs:
            `period`: Dashboard period, usually `24h`, `7d`, or `30d`.
            `project_id`: Optional project override. Defaults to the client
              project id.
          Returns:
            The `kpis` block from the dashboard payload.

      `kpi_deltas(*, period="24h", project_id=None) -> dict[str, float | None]`
          Inputs:
            `period`: Dashboard period, usually `24h`, `7d`, or `30d`.
            `project_id`: Optional project override. Defaults to the client
              project id.
          Returns:
            The `deltas` dictionary from `kpis`. Each value is a percentage
            change as a float, or `None` when there is no prior baseline.

      `activity(*, period="24h", project_id=None) -> list[dict[str, Any]]`
          Inputs:
            `period`: Dashboard period, usually `24h`, `7d`, or `30d`.
            `project_id`: Optional project override. Defaults to the client
              project id.
          Returns:
            The dashboard activity series: a list of `{bucket, traces, errors}`
            rows sorted by bucket.

      `cost_by_model(*, period="24h", project_id=None) -> list[dict[str, Any]]`
          Inputs:
            `period`: Dashboard period, usually `24h`, `7d`, or `30d`.
            `project_id`: Optional project override. Defaults to the client
              project id.
          Returns:
            The dashboard cost-by-model table: a list of `{model, cost_usd}`
            rows.

      `reliability(*, period="24h", project_id=None) -> dict[str, int]`
          Inputs:
            `period`: Dashboard period, usually `24h`, `7d`, or `30d`.
            `project_id`: Optional project override. Defaults to the client
              project id.
          Returns:
            A dictionary with integer counters for `success`, `error`, and
            `running` traces.

      `agents(*, period="24h", project_id=None) -> list[dict[str, Any]]`
          Inputs:
            `period`: Dashboard period, usually `24h`, `7d`, or `30d`.
            `project_id`: Optional project override. Defaults to the client
              project id.
          Returns:
            The dashboard agent table: a list of `{name, traces, error_rate,
            p95_duration_ms}` rows.

      `token_analytics(*, window="1h", period="24h", project_id=None) -> dict[str, Any]`
          Inputs:
            `window`: Analytics window key. Use `1h`, `1d`, or `1m`.
            `period`: Dashboard period, usually `24h`, `7d`, or `30d`.
            `project_id`: Optional project override. Defaults to the client
              project id.
          Returns:
            The selected token analytics window, with `summary` and `series`
            sections.

      `cost_analytics(*, window="1h", period="24h", project_id=None) -> dict[str, Any]`
          Inputs:
            `window`: Analytics window key. Use `1h`, `1d`, or `1m`.
            `period`: Dashboard period, usually `24h`, `7d`, or `30d`.
            `project_id`: Optional project override. Defaults to the client
              project id.
          Returns:
            The selected cost analytics window, with `summary` and `series`
            sections.

      `trace_analytics(*, window="1h", period="24h", project_id=None) -> dict[str, Any]`
          Inputs:
            `window`: Analytics window key. Use `1h`, `1d`, or `1m`.
            `period`: Dashboard period, usually `24h`, `7d`, or `30d`.
            `project_id`: Optional project override. Defaults to the client
              project id.
          Returns:
            The selected trace analytics window, with `summary` and `series`
            sections.

      `llm_analytics(*, window="1h", period="24h", project_id=None) -> dict[str, Any]`
          Inputs:
            `window`: Analytics window key. Use `1h`, `1d`, or `1m`.
            `period`: Dashboard period, usually `24h`, `7d`, or `30d`.
            `project_id`: Optional project override. Defaults to the client
              project id.
          Returns:
            The selected LLM analytics window, with `summary` and `series`
            sections.

      `tool_analytics(*, window="1h", period="24h", project_id=None) -> dict[str, Any]`
          Inputs:
            `window`: Analytics window key. Use `1h`, `1d`, or `1m`.
            `period`: Dashboard period, usually `24h`, `7d`, or `30d`.
            `project_id`: Optional project override. Defaults to the client
              project id.
          Returns:
            The selected tool analytics window, with `series` rows for the top
            tools in that window.

      `total_traces(*, period="24h", project_id=None) -> int`
          Inputs:
            `period`: Dashboard period, usually `24h`, `7d`, or `30d`.
            `project_id`: Optional project override. Defaults to the client
              project id.
          Returns:
            The total trace count KPI as an integer.

      `trace_count(*, period="24h", project_id=None) -> int`
          Inputs:
            `period`: Dashboard period, usually `24h`, `7d`, or `30d`.
            `project_id`: Optional project override. Defaults to the client
              project id.
          Returns:
            Alias for `total_traces(...)`; returns the same integer count.

      `success_rate(*, period="24h", project_id=None) -> float`
          Inputs:
            `period`: Dashboard period, usually `24h`, `7d`, or `30d`.
            `project_id`: Optional project override. Defaults to the client
              project id.
          Returns:
            The success-rate KPI as a percentage float between `0` and `100`.

      `total_cost_usd(*, period="24h", project_id=None) -> float`
          Inputs:
            `period`: Dashboard period, usually `24h`, `7d`, or `30d`.
            `project_id`: Optional project override. Defaults to the client
              project id.
          Returns:
            The total cost KPI as a float in USD.

      `root_p95_duration_ms(*, period="24h", project_id=None) -> float`
          Inputs:
            `period`: Dashboard period, usually `24h`, `7d`, or `30d`.
            `project_id`: Optional project override. Defaults to the client
              project id.
          Returns:
            The 95th percentile root-span duration as a float in
            milliseconds.

      `total_input_tokens(*, window="1h", period="24h", project_id=None) -> int`
          Inputs:
            `window`: Analytics window key. Use `1h`, `1d`, or `1m`.
            `period`: Dashboard period, usually `24h`, `7d`, or `30d`.
            `project_id`: Optional project override. Defaults to the client
              project id.
          Returns:
            The input-token total for the selected analytics window.

      `total_output_tokens(*, window="1h", period="24h", project_id=None) -> int`
          Inputs:
            `window`: Analytics window key. Use `1h`, `1d`, or `1m`.
            `period`: Dashboard period, usually `24h`, `7d`, or `30d`.
            `project_id`: Optional project override. Defaults to the client
              project id.
          Returns:
            The output-token total for the selected analytics window.

      `total_tokens(*, window="1h", period="24h", project_id=None) -> int`
          Inputs:
            `window`: Analytics window key. Use `1h`, `1d`, or `1m`.
            `period`: Dashboard period, usually `24h`, `7d`, or `30d`.
            `project_id`: Optional project override. Defaults to the client
              project id.
          Returns:
            The total token count for the selected analytics window.

      `list_logs(*, period="24h", search="", event_type=None, limit=100, offset=0, project_id=None) -> dict[str, Any]`
          Inputs:
            `period`: Log period filter. Use `1h`, `24h`, `7d`, `30d`, or
              `all`.
            `search`: Case-insensitive substring filter applied to span id,
              trace id, name, model, and agent name.
            `event_type`: Optional exact event-type filter.
            `limit`: Maximum number of rows to return. The backend accepts
              values from `1` to `500`.
            `offset`: Starting row offset for pagination.
            `project_id`: Optional project override. Defaults to the client
              project id.
          Returns:
            The paginated log payload described in the payload shapes section
            below.

    Method inputs and return values:
      Dashboard helpers on the module level accept the same read inputs as the
      client methods plus `database_url` and `database_path`.
      `database_url` always wins over `database_path` when both are provided.
      `window` values are limited to `1h`, `1d`, and `1m`.
      The typed dashboard period values are `24h`, `7d`, and `30d`.
      If `database_url` and `project_id` are omitted, the client falls back to
      `DATABASE_URL` and `AUDIT_TRAIL_PROJECT_ID` environment values.

    Payload shapes:
      Dashboard payload:
        `period`: Echo of the requested period string.
        `generated_at`: UTC ISO 8601 timestamp with `Z`.
        `kpis`: Dictionary with `total_traces` (int), `success_rate` (float),
          `total_cost_usd` (float), `root_p95_duration_ms` (float), and
          `deltas`.
        `kpis.deltas`: Dictionary with `total_traces`, `success_rate`, and
          `total_cost_usd` percentage changes as `float | None`.
        `activity`: List of `{bucket, traces, errors}` rows.
        `cost_by_model`: List of `{model, cost_usd}` rows.
        `reliability`: Dictionary with `success`, `error`, and `running`
          counters.
        `token_analytics`: Window map keyed by `1h`, `1d`, and `1m`. Each
          entry has `summary` and `series`.
        `cost_analytics`: Window map keyed by `1h`, `1d`, and `1m`. Each
          entry has `summary` and `series`.
        `llm_analytics`: Window map keyed by `1h`, `1d`, and `1m`. Each entry
          has `summary` and `series`.
        `tool_analytics`: Window map keyed by `1h`, `1d`, and `1m`. Each entry
          has `series`.
        `trace_analytics`: Window map keyed by `1h`, `1d`, and `1m`. Each
          entry has `series`.
        `agents`: List of `{name, traces, error_rate, p95_duration_ms}` rows.

      Analytics window payload:
        `summary`: Aggregated totals for the selected window.
        `series`: List of bucketed rows sorted by bucket.
        Token series rows contain `bucket`, `input_tokens`, `output_tokens`,
          and `total_tokens`.
        Cost series rows contain `bucket` and `cost_usd`.
        LLM series rows contain `bucket`, `call_count`, and `avg_latency_ms`.
        Trace series rows contain `bucket`, `trace_count`, `avg_latency_ms`,
          and `error_rate`.
        Tool series rows contain `tool_name`, `run_count`, `error_rate`, and
          `avg_latency_ms`, sorted by run count.

      Log payload:
        `items`: List of span dictionaries with fields:
          `id`, `trace_id`, `parent_span_id`, `depth`, `name`, `event_type`,
          `agent_name`, `model`, `started_at`, `duration_ms`, `cost_usd`,
          `status`, `input`, `output`, `tool_calls`, `input_tokens`,
          `output_tokens`, `token_count`, `stop_reason`, `reasoning`,
          `summary`, `error`, and `metadata`.
        `total`: Total number of matching rows before pagination.
        `trace_count`: Distinct trace count across the filtered result set.
        `limit`: Echo of the requested limit.
        `offset`: Echo of the requested offset.
        `has_more`: Boolean indicating whether more rows exist after the page.
        `generated_at`: UTC ISO 8601 timestamp with `Z`.
        `depth` is derived from the span tree and capped at 12.
        `status` is `success`, `running`, or `error`.
        `summary` is a display string derived from error, reasoning, stop
          reason, or name.
        `metadata` is the sanitized metadata payload.

    Public aliases:
      AuditTrailClient -> AuditTrailDashboardClient
      AuditTrailClientContext -> AuditAgentClientContext
      LogsMetrics -> AuditTrailDashboardClient

    Lower-level submodule helpers:
      `audit_trail.sdk.dashboard.dashboard_data(*, project_id, period="24h", database_url=None, database_path=None) -> dict[str, Any]`
          Inputs:
            `project_id`: Required project id for the read.
            `period`: Backend dashboard period. The backend accepts `1h`,
              `1d`, `1m`, `24h`, `7d`, and `30d`.
            `database_url`: Explicit database URL. Optional.
            `database_path`: SQLite file path shortcut. Optional.
          Returns:
            The full dashboard payload directly from the backend route.

      `audit_trail.sdk.dashboard.logs_data(*, project_id, period="24h", search="", event_type=None, limit=100, offset=0, database_url=None, database_path=None) -> dict[str, Any]`
          Inputs:
            `project_id`: Required project id for the read.
            `period`: Backend log period. The backend accepts `1h`, `24h`,
              `7d`, `30d`, and `all`.
            `search`: Case-insensitive substring filter.
            `event_type`: Optional exact event-type filter.
            `limit`: Maximum rows to return, from `1` to `500`.
            `offset`: Starting row offset.
            `database_url`: Explicit database URL. Optional.
            `database_path`: SQLite file path shortcut. Optional.
          Returns:
            The paginated log payload directly from the backend route.

    Utility helpers:
      `help_text() -> str`
          Inputs:
            None.
          Returns:
            The full SDK help text as a string.

      `help() -> str`
          Inputs:
            None.
          Returns:
            Alias for `help_text()`.
    """
).strip()


def help_text() -> str:
    """Return the SDK help text."""

    return SDK_HELP_TEXT


def help() -> str:
    """Alias for ``help_text``."""

    return help_text()
