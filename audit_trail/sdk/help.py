"""Human-readable help text for the Audit Trail SDK."""

from __future__ import annotations

from textwrap import dedent


SDK_HELP_TEXT = dedent(
    """
    Audit Trail SDK

    Purpose:
      Wrap supported AI clients so logs are intercepted and written through the
      backend/database flow already implemented in the project.
      Read dashboard and log metrics directly from the database using the same
      payloads the web app already serves.

    Core entrypoints from ``audit_trail``:
      wrap(client) -> wrapped client/context manager
          Wrap a supported AI client so its calls are intercepted and logged.
          Takes:
            client  The AI client instance to wrap.
          Returns:
            A wrapped client or client context object from the backend wrapper.

      AuditAgentClientContext
          Alias for the wrapper context class returned by ``wrap``.

      init_db(database_url=None, database_path=None) -> str
          Create or upgrade the database schema used by the SDK and web app.
          Takes:
            database_url   Explicit database URL. Optional.
            database_path  Local database file path. Optional.
          Returns:
            The resolved database URL that was initialized.

      AuditTrailDashboardClient(database_url=None, database_path=None, project_id=None)
          Read dashboard and log data directly from the configured database.
          Takes:
            database_url   Explicit database URL. Optional.
            database_path  Local database file path. Optional.
            project_id     Project id to read from. Optional.
          Returns:
            A client instance with dashboard and log read methods.

    Module-level dashboard helpers:
      dashboard(...)->dict
          Return the full dashboard payload.
      kpis(...)->dict
          Return only the KPI block from the dashboard payload.
      kpi_deltas(...)->dict
          Return the KPI delta block from the dashboard payload.
      activity(...)->list[dict]
          Return the activity series used by the dashboard.
      cost_by_model(...)->list[dict]
          Return the cost-by-model breakdown used by the dashboard.
      reliability(...)->dict
          Return success, error, and running counters.
      agents(...)->list[dict]
          Return the agent performance table.
      list_logs(...)->dict
          Return the paginated log payload.
      trace_count(...)->int
          Alias for total traces.
      total_traces(...)->int
          Return the total trace count KPI.
      success_rate(...)->float
          Return the success rate KPI.
      total_cost_usd(...)->float
          Return the total cost KPI.
      root_p95_duration_ms(...)->float
          Return the root span p95 duration KPI.
      token_analytics(...)->dict
          Return token analytics for a requested window.
      cost_analytics(...)->dict
          Return cost analytics for a requested window.
      trace_analytics(...)->dict
          Return trace analytics for a requested window.
      llm_analytics(...)->dict
          Return LLM analytics for a requested window.
      tool_analytics(...)->dict
          Return tool analytics for a requested window.
      total_input_tokens(...)->int
          Return the input token total for a requested window.
      total_output_tokens(...)->int
          Return the output token total for a requested window.
      total_tokens(...)->int
          Return the total token total for a requested window.

    Method inputs and return values:
      All dashboard helpers accept optional ``project_id``, ``database_url``, and
      ``database_path`` inputs unless stated otherwise.
      Analytics helpers accept ``window`` values of ``1h``, ``1d``, or ``1m``.
      Dashboard period values are typically ``24h``, ``7d``, or ``30d``.
      If ``database_url`` and ``project_id`` are omitted, the client falls back
      to ``DATABASE_URL`` and ``AUDIT_TRAIL_PROJECT_ID`` environment values.

    Public aliases:
      AuditTrailClient -> AuditTrailDashboardClient
      AuditTrailClientContext -> AuditAgentClientContext
      LogsMetrics -> AuditTrailDashboardClient

    Lower-level submodule helpers:
      audit_trail.sdk.dashboard.dashboard_data(...)
          Return the full dashboard payload directly.
      audit_trail.sdk.dashboard.logs_data(...)
          Return the paginated log payload directly.
    """
).strip()


def help_text() -> str:
    """Return the SDK help text."""

    return SDK_HELP_TEXT


def help() -> str:
    """Alias for ``help_text``."""

    return help_text()
