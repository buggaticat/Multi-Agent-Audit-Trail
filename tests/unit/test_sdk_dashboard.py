from __future__ import annotations

from importlib import import_module

sdk = import_module("audit_trail.sdk")
sdk_dashboard = import_module("audit_trail.sdk.dashboard")


def _payload() -> dict[str, object]:
    token_window = {"summary": {"input_tokens": 12, "output_tokens": 8, "total_tokens": 20}, "series": []}
    cost_window = {"summary": {"cost_usd": 1.25}, "series": []}
    trace_window = {"series": []}
    llm_window = {"summary": {"call_count": 3, "avg_latency_ms": 42.0}, "series": []}
    tool_window = {"series": []}
    return {
        "period": "24h",
        "generated_at": "2026-07-31T00:00:00Z",
        "kpis": {
            "total_traces": 7,
            "success_rate": 88.5,
            "total_cost_usd": 1.25,
            "root_p95_duration_ms": 150.0,
            "deltas": {"total_traces": 1, "success_rate": 0.5, "total_cost_usd": 0.25},
        },
        "activity": [{"bucket": "2026-07-31T00:00:00Z", "traces": 7, "errors": 1}],
        "cost_by_model": [{"model": "gpt-test", "cost_usd": 1.25}],
        "reliability": {"success": 6, "error": 1, "running": 0},
        "token_analytics": {"1h": token_window, "1d": token_window, "1m": token_window},
        "cost_analytics": {"1h": cost_window, "1d": cost_window, "1m": cost_window},
        "trace_analytics": {"1h": trace_window, "1d": trace_window, "1m": trace_window},
        "llm_analytics": {"1h": llm_window, "1d": llm_window, "1m": llm_window},
        "tool_analytics": {"1h": tool_window, "1d": tool_window, "1m": tool_window},
        "agents": [{"name": "Main", "traces": 4, "error_rate": 0.0, "p95_duration_ms": 15.5}],
    }


def test_sdk_root_exposes_all_dashboard_metrics(monkeypatch) -> None:
    payload = _payload()
    log_payload = {
        "items": [{"id": "span-1"}],
        "total": 1,
        "trace_count": 1,
        "has_more": False,
        "generated_at": payload["generated_at"],
    }
    monkeypatch.setattr(sdk_dashboard, "dashboard_data", lambda **_kwargs: payload)
    monkeypatch.setattr(sdk_dashboard, "logs_data", lambda **_kwargs: log_payload)

    assert sdk.dashboard(database_url="sqlite:///test.db", project_id="project-a") == payload
    assert sdk.kpis(database_url="sqlite:///test.db", project_id="project-a") == payload["kpis"]
    assert sdk.kpi_deltas(database_url="sqlite:///test.db", project_id="project-a") == payload["kpis"]["deltas"]
    assert sdk.activity(database_url="sqlite:///test.db", project_id="project-a") == payload["activity"]
    assert sdk.cost_by_model(database_url="sqlite:///test.db", project_id="project-a") == payload["cost_by_model"]
    assert sdk.reliability(database_url="sqlite:///test.db", project_id="project-a") == payload["reliability"]
    assert sdk.agents(database_url="sqlite:///test.db", project_id="project-a") == payload["agents"]
    assert sdk.token_analytics(database_url="sqlite:///test.db", project_id="project-a")["summary"]["total_tokens"] == 20
    assert sdk.cost_analytics(database_url="sqlite:///test.db", project_id="project-a")["summary"]["cost_usd"] == 1.25
    assert sdk.trace_analytics(database_url="sqlite:///test.db", project_id="project-a") == payload["trace_analytics"]["1h"]
    assert sdk.llm_analytics(database_url="sqlite:///test.db", project_id="project-a")["summary"]["call_count"] == 3
    assert sdk.tool_analytics(database_url="sqlite:///test.db", project_id="project-a") == payload["tool_analytics"]["1h"]
    assert sdk.total_traces(database_url="sqlite:///test.db", project_id="project-a") == 7
    assert sdk.trace_count(database_url="sqlite:///test.db", project_id="project-a") == 7
    assert sdk.success_rate(database_url="sqlite:///test.db", project_id="project-a") == 88.5
    assert sdk.total_cost_usd(database_url="sqlite:///test.db", project_id="project-a") == 1.25
    assert sdk.root_p95_duration_ms(database_url="sqlite:///test.db", project_id="project-a") == 150.0
    assert sdk.total_input_tokens(database_url="sqlite:///test.db", project_id="project-a") == 12
    assert sdk.total_output_tokens(database_url="sqlite:///test.db", project_id="project-a") == 8
    assert sdk.total_tokens(database_url="sqlite:///test.db", project_id="project-a") == 20
    assert sdk.list_logs(database_url="sqlite:///test.db", project_id="project-a") == log_payload


def test_sdk_module_keeps_wrapper_export() -> None:
    assert callable(sdk.wrap)
    assert not hasattr(sdk, "AuditTrailDashboardClient")
    assert not hasattr(sdk, "AuditTrailClient")
    assert not hasattr(sdk, "AuditAgentClientContext")
    assert not hasattr(sdk, "AuditTrailClientContext")


def test_sdk_help_describes_the_public_surface() -> None:
    help_text = sdk.help()

    assert "Audit Trail SDK" in help_text
    assert "Public functions from `audit_trail.sdk`:" in help_text
    for fragment in [
        "activity(",
        "agents(",
        "cost_analytics(",
        "cost_by_model(",
        "dashboard(",
        "help() -> str",
        "help_text() -> str",
        "kpi_deltas(",
        "kpis(",
        "list_logs(",
        "llm_analytics(",
        "reliability(",
        "root_p95_duration_ms(",
        "success_rate(",
        "token_analytics(",
        "tool_analytics(",
        "total_cost_usd(",
        "total_input_tokens(",
        "total_output_tokens(",
        "total_tokens(",
        "total_traces(",
        "trace_analytics(",
        "trace_count(",
        "wrap(client, tracer=None, cost_calculator=None, provider=None)",
    ]:
        assert fragment in help_text
    assert "automatically writes completed spans" in help_text
    assert "metadata=None" not in help_text
    assert "model=None" not in help_text
    assert "AuditTrailDashboardClient" not in help_text
    assert "AuditAgentClientContext" not in help_text
    assert "AuditTrailClientContext" not in help_text
    assert "Purpose:" not in help_text
    assert "Client methods:" not in help_text
    assert "Payload shapes:" not in help_text
    assert "Lower-level submodule helpers:" not in help_text
    assert "dashboard_data" not in help_text
    assert "logs_data" not in help_text
