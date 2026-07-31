from __future__ import annotations

import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import StaticPool

from backend.chatbot.agent.tools import execute_sql
from database.database import Base
from database import db_models  # noqa: F401


async def _engine():
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await connection.execute(
            text(
                "INSERT INTO traces "
                "(id, project_id, name, total_tokens, total_cost_usd, status, created_at) VALUES "
                "('trace-a', 'project-a', 'A trace', 10, 0.1, 'error', CURRENT_TIMESTAMP), "
                "('trace-b', 'project-b', 'B trace', 20, 0.2, 'completed', CURRENT_TIMESTAMP)"
            )
        )
        await connection.execute(
            text(
                "INSERT INTO spans "
                "(id, trace_id, name, event_type, timestamp, duration_ms, token_count, cost_usd, created_at) VALUES "
                "('span-a', 'trace-a', 'model call A', 'llm', CURRENT_TIMESTAMP, 100, 10, 0.1, CURRENT_TIMESTAMP), "
                "('span-b', 'trace-b', 'model call B', 'llm', CURRENT_TIMESTAMP, 200, 20, 0.2, CURRENT_TIMESTAMP)"
            )
        )
    return engine


def test_execute_sql_is_scoped_by_server_owned_project_cte() -> None:
    async def run() -> None:
        engine = await _engine()
        try:
            rows = await execute_sql(
                "project-a",
                "SELECT id, trace_id, name FROM llm_spans_view ORDER BY id",
                engine=engine,
            )
            assert rows == [{"id": "span-a", "trace_id": "trace-a", "name": "model call A"}]
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_aggregate_cannot_include_another_project() -> None:
    async def run() -> None:
        engine = await _engine()
        try:
            rows = await execute_sql(
                "project-a",
                "SELECT COUNT(*) AS span_count, SUM(cost_usd) AS cost FROM llm_spans_view",
                engine=engine,
            )
            assert rows == [{"span_count": 1, "cost": 0.1}]
        finally:
            await engine.dispose()

    asyncio.run(run())
