"""Public entrypoint for the Audit Trail SDK."""

from __future__ import annotations

from typing import Any

from .dashboard import (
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

def __getattr__(name: str) -> Any:
    """Load backend-dependent SDK exports only when requested."""

    if name == "wrap":
        from .wrap import wrap as wrap_fn

        globals()["wrap"] = wrap_fn
        return wrap_fn
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "activity",
    "agents",
    "cost_analytics",
    "cost_by_model",
    "dashboard",
    "help",
    "help_text",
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
