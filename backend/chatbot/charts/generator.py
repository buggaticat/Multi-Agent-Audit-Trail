from __future__ import annotations

from typing import Any

from backend.chatbot.agent.tools import execute_sql
from backend.chatbot.db.schemas import ChartRequest


def build_plotly_figure(chart_type: str, rows: list[dict[str, Any]], **kwargs: Any) -> dict[str, Any]:
    if chart_type not in {"line", "bar", "scatter", "pie"}:
        raise ValueError(f"Chart type '{chart_type}' is not supported.")
    x = kwargs.get("x") or kwargs.get("names")
    y = kwargs.get("y") or kwargs.get("values")
    color = kwargs.get("color")
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault(str(row.get(color)) if color else "", []).append(row)
    data: list[dict[str, Any]] = []
    for name, group in groups.items():
        if chart_type == "pie":
            trace: dict[str, Any] = {"type": "pie", "labels": [r.get(x) for r in group], "values": [r.get(y) for r in group]}
        else:
            trace = {"type": "scatter" if chart_type in {"line", "scatter"} else "bar", "x": [r.get(x) for r in group], "y": [r.get(y) for r in group]}
            if chart_type == "line":
                trace["mode"] = "lines+markers"
        if color:
            trace["name"] = name
        data.append(trace)
    return {"data": data, "layout": {}}


async def generate_chart(project_id: str, request: ChartRequest) -> dict[str, Any]:
    rows = await execute_sql(project_id, request.sql)
    if not rows:
        raise ValueError("The chart query returned no rows.")

    columns = set(rows[0])
    requested_columns = {request.x, request.y} | ({request.color} if request.color else set())
    missing = requested_columns - columns
    if missing:
        raise ValueError(f"Chart query is missing required column(s): {sorted(missing)}")

    kwargs: dict[str, Any] = {"x": request.x, "y": request.y}
    if request.color:
        kwargs["color"] = request.color
    if request.chart_type == "pie":
        kwargs = {"names": request.x, "values": request.y}
        if request.color:
            kwargs["color"] = request.color

    figure_json = build_plotly_figure(request.chart_type, rows, **kwargs)
    figure_json["layout"]["title"] = {"text": request.title}
    return {
        "title": request.title,
        "row_count": len(rows),
        "sql": request.sql,
        "figure": figure_json,
    }
