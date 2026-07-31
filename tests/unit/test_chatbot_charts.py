from __future__ import annotations

import asyncio

from backend.chatbot.charts import generator
from backend.chatbot.db.schemas import ChartRequest


def test_chart_generator_uses_fixed_contract(monkeypatch) -> None:
    async def fake_execute_sql(project_id, sql):
        return [
            {"day": "2026-07-23", "calls": 2},
            {"day": "2026-07-24", "calls": 4},
        ]

    monkeypatch.setattr(
        generator,
        "execute_sql",
        fake_execute_sql,
    )
    result = asyncio.run(
        generator.generate_chart(
            "project-a",
            ChartRequest(
                title="Calls by day",
                sql="SELECT day, call_count AS calls FROM llm_span_metrics_view",
                chart_type="line",
                x="day",
                y="calls",
            ),
        )
    )
    assert result["row_count"] == 2
    assert result["figure"]["data"][0]["type"] == "scatter"
