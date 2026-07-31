"""Public entrypoint for the Audit Trail SDK."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .dashboard import (
    AuditTrailClient,
    AuditTrailDashboardClient,
    activity,
    agents,
    cost_analytics,
    cost_by_model,
    dashboard,
    kpi_deltas,
    kpis,
    list_logs,
    llm_analytics,
    reliability,
    root_p95_duration_ms,
    success_rate,
    token_analytics,
    tool_analytics,
    total_cost_usd,
    total_input_tokens,
    total_output_tokens,
    total_tokens,
    total_traces,
    trace_analytics,
    trace_count,
)
from .help import help, help_text
from ..cli.db import init_database


def init_db(database_url: str | None = None, database_path: str | Path | None = None) -> str:
    """Create or upgrade the local database schema."""

    return init_database(database_url=database_url, database_path=database_path)


def __getattr__(name: str) -> Any:
    """Load backend-dependent SDK exports only when requested."""

    if name in {"AuditAgentClientContext", "AuditTrailClientContext", "wrap"}:
        from .wrap import AuditAgentClientContext, wrap as wrap_fn

        globals()["AuditAgentClientContext"] = AuditAgentClientContext
        globals()["AuditTrailClientContext"] = AuditAgentClientContext
        globals()["wrap"] = wrap_fn
        return globals()[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "AuditTrailClient",
    "AuditAgentClientContext",
    "AuditTrailClientContext",
    "AuditTrailDashboardClient",
    "activity",
    "agents",
    "cost_analytics",
    "cost_by_model",
    "dashboard",
    "help",
    "help_text",
    "init_db",
    "kpi_deltas",
    "kpis",
    "list_logs",
    "llm_analytics",
    "reliability",
    "root_p95_duration_ms",
    "success_rate",
    "token_analytics",
    "tool_analytics",
    "total_cost_usd",
    "total_input_tokens",
    "total_output_tokens",
    "total_tokens",
    "total_traces",
    "trace_analytics",
    "trace_count",
    "wrap",
]
