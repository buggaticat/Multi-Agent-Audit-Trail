from __future__ import annotations

import json
import time
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from backend.chatbot.config import config
from backend.chatbot.db.schemas import LogPanelRequest
from backend.chatbot.security.masking import enforce_result_limit, sanitize_for_llm, validate_read_only_sql


def _async_database_url(url: str) -> str:
    if url.startswith("sqlite+aiosqlite://") or url.startswith("postgresql+asyncpg://"):
        return url
    if url.startswith("sqlite://"):
        return url.replace("sqlite://", "sqlite+aiosqlite://", 1)
    for prefix in ("postgresql+psycopg2://", "postgresql+psycopg://", "postgresql://", "postgres://"):
        if url.startswith(prefix):
            return url.replace(prefix, "postgresql+asyncpg://", 1)
    raise RuntimeError("CHATBOT_DATABASE_URL must use SQLite or PostgreSQL.")


def _build_engine() -> AsyncEngine:
    database_url = _async_database_url(config.chatbot_database_url)
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_async_engine(database_url, connect_args=connect_args, pool_pre_ping=True)


_chatbot_engine = _build_engine()

_SCOPED_RELATIONS_SQL = """
WITH llm_traces_view AS (
    SELECT id, project_id, name, root_span_id, model, started_at, ended_at,
           total_tokens, total_cost_usd, status
    FROM traces
    WHERE project_id = :_chatbot_project_id
),
llm_spans_view AS (
    SELECT t.project_id, s.id, s.trace_id, s.parent_span_id, s.root_span_id,
           s.name, s.model, s.agent_name, s.event_type, s.timestamp, s.duration_ms,
           s.input, s.output, s.tool_calls, s.reasoning, s.error, s.metadata,
           s.input_tokens, s.output_tokens, s.token_count, s.cost_usd, s.stop_reason
    FROM spans AS s
    JOIN traces AS t ON t.id = s.trace_id
    WHERE t.project_id = :_chatbot_project_id
),
llm_span_metrics_view AS (
    SELECT t.project_id, DATE(s.timestamp) AS day, s.event_type,
           COUNT(*) AS call_count,
           COALESCE(SUM(s.cost_usd), 0) AS total_cost_usd,
           COALESCE(SUM(s.token_count), 0) AS total_tokens,
           COALESCE(AVG(s.duration_ms), 0) AS avg_duration_ms,
           SUM(CASE WHEN s.error IS NOT NULL THEN 1 ELSE 0 END) AS error_count
    FROM spans AS s
    JOIN traces AS t ON t.id = s.trace_id
    WHERE t.project_id = :_chatbot_project_id
    GROUP BY t.project_id, DATE(s.timestamp), s.event_type
)
"""


def get_schema_description() -> str:
    return (
        "Approved project-scoped relations:\n"
        "- llm_traces_view(id, project_id, name, root_span_id, model, started_at, ended_at, "
        "total_tokens, total_cost_usd, status)\n"
        "- llm_spans_view(project_id, id, trace_id, parent_span_id, root_span_id, name, model, "
        "agent_name, event_type, timestamp, duration_ms, input, output, tool_calls, reasoning, "
        "error, metadata, input_tokens, output_tokens, token_count, cost_usd, stop_reason)\n"
        "- llm_span_metrics_view(project_id, day, event_type, call_count, total_cost_usd, "
        "total_tokens, avg_duration_ms, error_count)\n"
        "All relations are already restricted to the authenticated project. Never query base tables."
    )


def _json_safe(value: Any) -> Any:
    if isinstance(value, (datetime, date, Decimal)):
        return str(value)
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value


async def execute_sql(
    project_id: str,
    sql: str,
    params: dict[str, Any] | None = None,
    *,
    engine: AsyncEngine | None = None,
) -> list[dict[str, Any]]:
    """Execute one bounded query against server-created, project-scoped relations."""
    if not project_id:
        raise ValueError("project_id is required.")
    validate_read_only_sql(sql)
    bounded_sql = enforce_result_limit(sql, config.default_limit, config.max_rows)
    statement = f"{_SCOPED_RELATIONS_SQL}\n{bounded_sql}"
    bound_params = dict(params or {})
    bound_params["_chatbot_project_id"] = project_id
    db_engine = engine or _chatbot_engine

    async with db_engine.connect() as connection:
        raw_sqlite = None
        deadline = time.monotonic() + config.sql_timeout_seconds
        if connection.dialect.name == "postgresql":
            await connection.execute(text("SET TRANSACTION READ ONLY"))
            await connection.execute(
                text("SELECT set_config('statement_timeout', :timeout_value, true)"),
                {"timeout_value": f"{config.sql_timeout_seconds}s"},
            )
        elif connection.dialect.name == "sqlite":
            await connection.execute(text("PRAGMA query_only = ON"))
            raw_connection = await connection.get_raw_connection()
            raw_sqlite = raw_connection.driver_connection
            await raw_sqlite.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 10_000)
        try:
            result = await connection.execute(text(statement), bound_params)
            rows = [dict(row._mapping) for row in result]
        finally:
            if raw_sqlite is not None:
                await raw_sqlite.set_progress_handler(None, 0)
                await connection.execute(text("PRAGMA query_only = OFF"))
    return _json_safe(rows)


async def run_sql_query(project_id: str, sql: str, purpose: str = "Log investigation") -> dict[str, Any]:
    rows = sanitize_for_llm(await execute_sql(project_id, sql))
    return {"purpose": purpose, "sql": sql, "row_count": len(rows), "rows": rows}


async def fetch_log_records(project_id: str, request: LogPanelRequest) -> dict[str, Any]:
    filters: list[str] = []
    params: dict[str, Any] = {}
    if request.trace_id:
        filters.append("trace_id = :trace_id")
        params["trace_id"] = request.trace_id
    if request.span_id:
        filters.append("id = :span_id")
        params["span_id"] = request.span_id
    if request.event_type:
        filters.append("event_type = :event_type")
        params["event_type"] = request.event_type

    where_clause = f"WHERE {' AND '.join(filters)}" if filters else ""
    sql = (
        "SELECT project_id, id, trace_id, parent_span_id, root_span_id, name, model, agent_name, "
        "event_type, timestamp, duration_ms, input, output, tool_calls, reasoning, error, metadata, input_tokens, output_tokens, "
        "token_count, cost_usd, stop_reason "
        f"FROM llm_spans_view {where_clause} ORDER BY timestamp DESC LIMIT :_log_limit"
    )
    params["_log_limit"] = request.limit
    rows = await execute_sql(project_id, sql, params)
    return {
        "title": request.title,
        "format": "json",
        "row_count": len(rows),
        "rows": rows,
        "sql": sql,
    }


def compact_tool_result(result: dict[str, Any], sample_rows: int = 30) -> str:
    """Serialize a bounded, sanitized tool result for the model context."""
    compact = dict(result)
    rows = compact.get("rows")
    if isinstance(rows, list) and len(rows) > sample_rows:
        compact["rows"] = rows[:sample_rows]
        compact["rows_note"] = f"Showing {sample_rows} of {len(rows)} rows."
    return json.dumps(compact, default=str, ensure_ascii=False)


async def close_chatbot_engine() -> None:
    await _chatbot_engine.dispose()
