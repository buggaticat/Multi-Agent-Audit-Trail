"""Dashboard and log read facades for the public SDK.

This module re-exposes the existing backend payloads through a stable Python
API without duplicating the dashboard aggregation logic.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal

from ..cli.db import normalize_database_url, session_scope

DashboardWindow = Literal["1h", "1d", "1m"]
DashboardPeriod = Literal["24h", "7d", "30d"]


def dashboard_data(
    *,
    project_id: str,
    period: str = "24h",
    database_url: str | None = None,
    database_path: str | Path | None = None,
) -> dict[str, Any]:
    """Return the same dashboard payload the web UI already consumes."""

    resolved = normalize_database_url(database_url, database_path)
    from backend.api.dashboard import dashboard as backend_dashboard

    with session_scope(resolved) as db:
        return backend_dashboard(project_id=project_id, period=period, db=db)


def logs_data(
    *,
    project_id: str,
    period: str = "24h",
    search: str = "",
    event_type: str | None = None,
    limit: int = 100,
    offset: int = 0,
    database_url: str | None = None,
    database_path: str | Path | None = None,
) -> dict[str, Any]:
    """Return the same paginated log payload used by the Logs view."""

    resolved = normalize_database_url(database_url, database_path)
    from backend.api.logs import list_logs as backend_list_logs

    with session_scope(resolved) as db:
        return backend_list_logs(
            project_id=project_id,
            search=search,
            event_type=event_type,
            period=period,
            limit=limit,
            offset=offset,
            db=db,
        )


class AuditTrailDashboardClient:
    """Read dashboard and log data directly from the configured database."""

    def __init__(
        self,
        database_url: str | None = None,
        database_path: str | Path | None = None,
        project_id: str | None = None,
    ) -> None:
        if database_url is not None or database_path is not None:
            self.database_url = normalize_database_url(database_url, database_path)
        else:
            self.database_url = os.environ.get("DATABASE_URL", "sqlite:///./audit_trail.db")
        self.project_id = project_id or os.environ.get("AUDIT_TRAIL_PROJECT_ID", "default")

    def close(self) -> None:
        """Close any long-lived resources.

        The current implementation opens short-lived sessions per call, so
        there is nothing to close yet.
        """

        return None

    def _project_id(self, project_id: str | None) -> str:
        """Resolve the project id for a read operation."""

        return project_id or self.project_id

    def dashboard(
        self,
        *,
        period: DashboardPeriod = "24h",
        project_id: str | None = None,
    ) -> dict[str, Any]:
        """Return the full dashboard payload already used by the web UI."""

        return dashboard_data(
            project_id=self._project_id(project_id),
            period=period,
            database_url=self.database_url,
        )

    def kpis(
        self,
        *,
        period: DashboardPeriod = "24h",
        project_id: str | None = None,
    ) -> dict[str, Any]:
        """Return only the KPI block from the dashboard payload."""

        return self.dashboard(period=period, project_id=project_id)["kpis"]

    def kpi_deltas(
        self,
        *,
        period: DashboardPeriod = "24h",
        project_id: str | None = None,
    ) -> dict[str, float | None]:
        """Return the KPI deltas exposed by the dashboard."""

        return self.kpis(period=period, project_id=project_id)["deltas"]

    def activity(
        self,
        *,
        period: DashboardPeriod = "24h",
        project_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return the activity time-series used by the dashboard."""

        return self.dashboard(period=period, project_id=project_id)["activity"]

    def cost_by_model(
        self,
        *,
        period: DashboardPeriod = "24h",
        project_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return the cost-by-model breakdown used by the dashboard."""

        return self.dashboard(period=period, project_id=project_id)["cost_by_model"]

    def reliability(
        self,
        *,
        period: DashboardPeriod = "24h",
        project_id: str | None = None,
    ) -> dict[str, int]:
        """Return the success/error/running counters used by the dashboard."""

        return self.dashboard(period=period, project_id=project_id)["reliability"]

    def agents(
        self,
        *,
        period: DashboardPeriod = "24h",
        project_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return the agent performance table used by the dashboard."""

        return self.dashboard(period=period, project_id=project_id)["agents"]

    def token_analytics(
        self,
        *,
        window: DashboardWindow = "1h",
        period: DashboardPeriod = "24h",
        project_id: str | None = None,
    ) -> dict[str, Any]:
        """Return the token analytics window for the requested bucket."""

        return self.dashboard(period=period, project_id=project_id)["token_analytics"][window]

    def cost_analytics(
        self,
        *,
        window: DashboardWindow = "1h",
        period: DashboardPeriod = "24h",
        project_id: str | None = None,
    ) -> dict[str, Any]:
        """Return the cost analytics window for the requested bucket."""

        return self.dashboard(period=period, project_id=project_id)["cost_analytics"][window]

    def trace_analytics(
        self,
        *,
        window: DashboardWindow = "1h",
        period: DashboardPeriod = "24h",
        project_id: str | None = None,
    ) -> dict[str, Any]:
        """Return the trace analytics window for the requested bucket."""

        return self.dashboard(period=period, project_id=project_id)["trace_analytics"][window]

    def llm_analytics(
        self,
        *,
        window: DashboardWindow = "1h",
        period: DashboardPeriod = "24h",
        project_id: str | None = None,
    ) -> dict[str, Any]:
        """Return the LLM analytics window for the requested bucket."""

        return self.dashboard(period=period, project_id=project_id)["llm_analytics"][window]

    def tool_analytics(
        self,
        *,
        window: DashboardWindow = "1h",
        period: DashboardPeriod = "24h",
        project_id: str | None = None,
    ) -> dict[str, Any]:
        """Return the tool analytics window for the requested bucket."""

        return self.dashboard(period=period, project_id=project_id)["tool_analytics"][window]

    def total_traces(
        self,
        *,
        period: DashboardPeriod = "24h",
        project_id: str | None = None,
    ) -> int:
        """Return the dashboard KPI for total traces."""

        return int(self.kpis(period=period, project_id=project_id)["total_traces"])

    def trace_count(
        self,
        *,
        period: DashboardPeriod = "24h",
        project_id: str | None = None,
    ) -> int:
        """Alias for the total trace KPI."""

        return self.total_traces(period=period, project_id=project_id)

    def success_rate(
        self,
        *,
        period: DashboardPeriod = "24h",
        project_id: str | None = None,
    ) -> float:
        """Return the dashboard KPI for success rate."""

        return float(self.kpis(period=period, project_id=project_id)["success_rate"])

    def total_cost_usd(
        self,
        *,
        period: DashboardPeriod = "24h",
        project_id: str | None = None,
    ) -> float:
        """Return the dashboard KPI for total cost."""

        return float(self.kpis(period=period, project_id=project_id)["total_cost_usd"])

    def root_p95_duration_ms(
        self,
        *,
        period: DashboardPeriod = "24h",
        project_id: str | None = None,
    ) -> float:
        """Return the dashboard KPI for root span p95 duration."""

        return float(self.kpis(period=period, project_id=project_id)["root_p95_duration_ms"])

    def total_input_tokens(
        self,
        *,
        window: DashboardWindow = "1h",
        period: DashboardPeriod = "24h",
        project_id: str | None = None,
    ) -> int:
        """Return the input token total for the requested analytics window."""

        return int(self.token_analytics(window=window, period=period, project_id=project_id)["summary"]["input_tokens"])

    def total_output_tokens(
        self,
        *,
        window: DashboardWindow = "1h",
        period: DashboardPeriod = "24h",
        project_id: str | None = None,
    ) -> int:
        """Return the output token total for the requested analytics window."""

        return int(self.token_analytics(window=window, period=period, project_id=project_id)["summary"]["output_tokens"])

    def total_tokens(
        self,
        *,
        window: DashboardWindow = "1h",
        period: DashboardPeriod = "24h",
        project_id: str | None = None,
    ) -> int:
        """Return the total token count for the requested analytics window."""

        return int(self.token_analytics(window=window, period=period, project_id=project_id)["summary"]["total_tokens"])

    def list_logs(
        self,
        *,
        period: str = "24h",
        search: str = "",
        event_type: str | None = None,
        limit: int = 100,
        offset: int = 0,
        project_id: str | None = None,
    ) -> dict[str, Any]:
        """Return the paginated log payload already used by the Logs view."""

        return logs_data(
            project_id=self._project_id(project_id),
            period=period,
            search=search,
            event_type=event_type,
            limit=limit,
            offset=offset,
            database_url=self.database_url,
        )

    def __enter__(self) -> "AuditTrailDashboardClient":
        """Allow use as a context manager."""

        return self

    def __exit__(self, *_exc: object) -> None:
        """Close the client when leaving a ``with`` block."""

        self.close()


AuditTrailClient = AuditTrailDashboardClient
LogsMetrics = AuditTrailDashboardClient


def _client(
    *,
    database_url: str | None = None,
    database_path: str | Path | None = None,
    project_id: str | None = None,
) -> AuditTrailDashboardClient:
    return AuditTrailDashboardClient(
        database_url=database_url,
        database_path=database_path,
        project_id=project_id,
    )


def dashboard(
    *,
    period: DashboardPeriod = "24h",
    project_id: str | None = None,
    database_url: str | None = None,
    database_path: str | Path | None = None,
) -> dict[str, Any]:
    return _client(
        database_url=database_url,
        database_path=database_path,
        project_id=project_id,
    ).dashboard(period=period)


def kpis(
    *,
    period: DashboardPeriod = "24h",
    project_id: str | None = None,
    database_url: str | None = None,
    database_path: str | Path | None = None,
) -> dict[str, Any]:
    return _client(
        database_url=database_url,
        database_path=database_path,
        project_id=project_id,
    ).kpis(period=period)


def kpi_deltas(
    *,
    period: DashboardPeriod = "24h",
    project_id: str | None = None,
    database_url: str | None = None,
    database_path: str | Path | None = None,
) -> dict[str, float | None]:
    return _client(
        database_url=database_url,
        database_path=database_path,
        project_id=project_id,
    ).kpi_deltas(period=period)


def activity(
    *,
    period: DashboardPeriod = "24h",
    project_id: str | None = None,
    database_url: str | None = None,
    database_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    return _client(
        database_url=database_url,
        database_path=database_path,
        project_id=project_id,
    ).activity(period=period)


def cost_by_model(
    *,
    period: DashboardPeriod = "24h",
    project_id: str | None = None,
    database_url: str | None = None,
    database_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    return _client(
        database_url=database_url,
        database_path=database_path,
        project_id=project_id,
    ).cost_by_model(period=period)


def reliability(
    *,
    period: DashboardPeriod = "24h",
    project_id: str | None = None,
    database_url: str | None = None,
    database_path: str | Path | None = None,
) -> dict[str, int]:
    return _client(
        database_url=database_url,
        database_path=database_path,
        project_id=project_id,
    ).reliability(period=period)


def agents(
    *,
    period: DashboardPeriod = "24h",
    project_id: str | None = None,
    database_url: str | None = None,
    database_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    return _client(
        database_url=database_url,
        database_path=database_path,
        project_id=project_id,
    ).agents(period=period)


def list_logs(
    *,
    period: str = "24h",
    search: str = "",
    event_type: str | None = None,
    limit: int = 100,
    offset: int = 0,
    project_id: str | None = None,
    database_url: str | None = None,
    database_path: str | Path | None = None,
) -> dict[str, Any]:
    return _client(
        database_url=database_url,
        database_path=database_path,
        project_id=project_id,
    ).list_logs(
        period=period,
        search=search,
        event_type=event_type,
        limit=limit,
        offset=offset,
    )


def trace_count(
    *,
    period: DashboardPeriod = "24h",
    project_id: str | None = None,
    database_url: str | None = None,
    database_path: str | Path | None = None,
) -> int:
    return total_traces(
        period=period,
        project_id=project_id,
        database_url=database_url,
        database_path=database_path,
    )


def total_traces(
    *,
    period: DashboardPeriod = "24h",
    project_id: str | None = None,
    database_url: str | None = None,
    database_path: str | Path | None = None,
) -> int:
    return _client(
        database_url=database_url,
        database_path=database_path,
        project_id=project_id,
    ).total_traces(period=period)


def success_rate(
    *,
    period: DashboardPeriod = "24h",
    project_id: str | None = None,
    database_url: str | None = None,
    database_path: str | Path | None = None,
) -> float:
    return _client(
        database_url=database_url,
        database_path=database_path,
        project_id=project_id,
    ).success_rate(period=period)


def total_cost_usd(
    *,
    period: DashboardPeriod = "24h",
    project_id: str | None = None,
    database_url: str | None = None,
    database_path: str | Path | None = None,
) -> float:
    return _client(
        database_url=database_url,
        database_path=database_path,
        project_id=project_id,
    ).total_cost_usd(period=period)


def root_p95_duration_ms(
    *,
    period: DashboardPeriod = "24h",
    project_id: str | None = None,
    database_url: str | None = None,
    database_path: str | Path | None = None,
) -> float:
    return _client(
        database_url=database_url,
        database_path=database_path,
        project_id=project_id,
    ).root_p95_duration_ms(period=period)


def token_analytics(
    *,
    window: DashboardWindow = "1h",
    period: DashboardPeriod = "24h",
    project_id: str | None = None,
    database_url: str | None = None,
    database_path: str | Path | None = None,
) -> dict[str, Any]:
    return _client(
        database_url=database_url,
        database_path=database_path,
        project_id=project_id,
    ).token_analytics(window=window, period=period)


def cost_analytics(
    *,
    window: DashboardWindow = "1h",
    period: DashboardPeriod = "24h",
    project_id: str | None = None,
    database_url: str | None = None,
    database_path: str | Path | None = None,
) -> dict[str, Any]:
    return _client(
        database_url=database_url,
        database_path=database_path,
        project_id=project_id,
    ).cost_analytics(window=window, period=period)


def trace_analytics(
    *,
    window: DashboardWindow = "1h",
    period: DashboardPeriod = "24h",
    project_id: str | None = None,
    database_url: str | None = None,
    database_path: str | Path | None = None,
) -> dict[str, Any]:
    return _client(
        database_url=database_url,
        database_path=database_path,
        project_id=project_id,
    ).trace_analytics(window=window, period=period)


def llm_analytics(
    *,
    window: DashboardWindow = "1h",
    period: DashboardPeriod = "24h",
    project_id: str | None = None,
    database_url: str | None = None,
    database_path: str | Path | None = None,
) -> dict[str, Any]:
    return _client(
        database_url=database_url,
        database_path=database_path,
        project_id=project_id,
    ).llm_analytics(window=window, period=period)


def tool_analytics(
    *,
    window: DashboardWindow = "1h",
    period: DashboardPeriod = "24h",
    project_id: str | None = None,
    database_url: str | None = None,
    database_path: str | Path | None = None,
) -> dict[str, Any]:
    return _client(
        database_url=database_url,
        database_path=database_path,
        project_id=project_id,
    ).tool_analytics(window=window, period=period)


def total_input_tokens(
    *,
    window: DashboardWindow = "1h",
    period: DashboardPeriod = "24h",
    project_id: str | None = None,
    database_url: str | None = None,
    database_path: str | Path | None = None,
) -> int:
    return _client(
        database_url=database_url,
        database_path=database_path,
        project_id=project_id,
    ).total_input_tokens(window=window, period=period)


def total_output_tokens(
    *,
    window: DashboardWindow = "1h",
    period: DashboardPeriod = "24h",
    project_id: str | None = None,
    database_url: str | None = None,
    database_path: str | Path | None = None,
) -> int:
    return _client(
        database_url=database_url,
        database_path=database_path,
        project_id=project_id,
    ).total_output_tokens(window=window, period=period)


def total_tokens(
    *,
    window: DashboardWindow = "1h",
    period: DashboardPeriod = "24h",
    project_id: str | None = None,
    database_url: str | None = None,
    database_path: str | Path | None = None,
) -> int:
    return _client(
        database_url=database_url,
        database_path=database_path,
        project_id=project_id,
    ).total_tokens(window=window, period=period)


__all__ = [
    "AuditTrailDashboardClient",
    "AuditTrailClient",
    "activity",
    "agents",
    "cost_analytics",
    "cost_by_model",
    "dashboard",
    "dashboard_data",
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
]
