from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.api.observability import router
from database.database import Base, get_db
from database.db_models import Span, Trace


def _client() -> TestClient:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine)
    now = datetime.now(timezone.utc)
    with session_factory() as session:
        session.add_all(
            [
                Trace(id="trace-a", project_id="project-a", name="A", root_span_id="span-a", started_at=now - timedelta(minutes=5), ended_at=now, total_cost_usd=0.2, status="completed"),
                Trace(id="trace-b", project_id="project-b", name="B", root_span_id="span-b", started_at=now - timedelta(minutes=5), ended_at=now, total_cost_usd=50, status="error"),
                Span(id="span-a", trace_id="trace-a", root_span_id="span-a", name="model call", model="gpt-test", agent_name="Researcher", event_type="llm", timestamp=now - timedelta(minutes=5), duration_ms=125, cost_usd=0.2, input_tokens=6, output_tokens=4, token_count=10, metadata_={"api_key": "secret", "safe": "value"}),
                Span(id="span-a-newer", trace_id="trace-a", root_span_id="span-a", parent_span_id="span-a", name="newer tool call", agent_name="Researcher", event_type="tool", timestamp=now - timedelta(minutes=1), duration_ms=25),
                Span(id="span-a-tool-2", trace_id="trace-a", root_span_id="span-a", parent_span_id="span-a", name="search_web", agent_name="Researcher", event_type="tool", timestamp=now - timedelta(minutes=2), duration_ms=50),
                Span(id="span-a-tool-3", trace_id="trace-a", root_span_id="span-a", parent_span_id="span-a", name="search_web", agent_name="Researcher", event_type="tool", timestamp=now - timedelta(minutes=3), duration_ms=75, error={"type": "ToolError", "message": "failed"}),
                Span(id="span-b", trace_id="trace-b", root_span_id="span-b", name="other project", model="gpt-test", agent_name="Planner", event_type="llm", timestamp=now - timedelta(minutes=5), duration_ms=500, cost_usd=50, error={"type": "Failure", "message": "no"}),
            ]
        )
        session.commit()

    app = FastAPI()
    app.include_router(router)

    def override_db():
        session: Session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_db
    return TestClient(app)


def test_logs_are_project_scoped_and_redacted() -> None:
    response = _client().get("/api/logs", params={"project_id": "project-a", "period": "24h"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 4
    assert payload["items"][0]["id"] == "span-a"
    assert payload["items"][0]["metadata"] == {"api_key": "[REDACTED]", "safe": "value"}


def test_logs_are_ordered_oldest_first() -> None:
    response = _client().get("/api/logs", params={"project_id": "project-a", "period": "24h"})
    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == ["span-a", "span-a-tool-3", "span-a-tool-2", "span-a-newer"]


def test_dashboard_aggregates_only_requested_project() -> None:
    response = _client().get("/api/dashboard", params={"project_id": "project-a", "period": "24h"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["kpis"]["total_traces"] == 1
    assert payload["kpis"]["total_cost_usd"] == 0.2
    assert payload["reliability"] == {"success": 1, "error": 0, "running": 0}
    assert payload["cost_by_model"] == [{"model": "gpt-test", "cost_usd": 0.2}]
    assert payload["cost_analytics"]["1d"]["summary"] == {"cost_usd": 0.2}
    assert any(item["cost_usd"] == 0.2 for item in payload["cost_analytics"]["1h"]["series"])
    assert payload["token_analytics"]["1d"]["summary"] == {"input_tokens": 6, "output_tokens": 4, "total_tokens": 10}
    assert any(item["total_tokens"] == 10 for item in payload["token_analytics"]["1h"]["series"])
    assert payload["llm_analytics"]["1d"]["summary"]["call_count"] == 1
    assert payload["llm_analytics"]["1d"]["summary"]["avg_latency_ms"] == 125
    assert any(item["call_count"] == 1 for item in payload["llm_analytics"]["1h"]["series"])
    assert any(item["avg_latency_ms"] == 125 for item in payload["llm_analytics"]["1h"]["series"])
    assert payload["tool_analytics"]["1d"]["series"][0]["tool_name"] == "search_web"
    assert payload["tool_analytics"]["1d"]["series"][0]["run_count"] == 2
    assert payload["tool_analytics"]["1d"]["series"][0]["error_rate"] == 50
    assert payload["tool_analytics"]["1d"]["series"][0]["avg_latency_ms"] == 62.5
    assert len(payload["tool_analytics"]["1d"]["series"]) == 2
    assert any(item["trace_count"] == 1 for item in payload["trace_analytics"]["1h"]["series"])
    assert any(item["avg_latency_ms"] > 0 for item in payload["trace_analytics"]["1h"]["series"])
    assert any(item["error_rate"] == 0 for item in payload["trace_analytics"]["1h"]["series"])
