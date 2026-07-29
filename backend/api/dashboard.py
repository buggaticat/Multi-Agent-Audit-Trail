from __future__ import annotations

from collections import defaultdict
from datetime import timezone
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from backend.api.observability_common import (
    _ERROR_STATUSES,
    _RUNNING_STATUSES,
    _LLM_WINDOWS,
    _TOKEN_WINDOWS,
    _TOOL_WINDOWS,
    _TRACE_WINDOWS,
    build_cost_window,
    build_llm_window,
    build_token_window,
    build_tool_window,
    build_trace_window,
    cost_summary_rows,
    delta,
    iso,
    llm_summary_rows,
    percentile,
    token_summary_rows,
    tool_summary_rows,
    trace_window_rows,
    utcnow,
    period_start,
)
from database.database import get_db
from database.db_models import Span, Trace

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard")
def dashboard(
    project_id: str = Query(min_length=1, max_length=128),
    period: str = Query(default="24h", pattern="^(24h|7d|30d)$"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    now = utcnow()
    start = period_start(period, now)
    previous_start = start - (now - start)
    current_rows = db.query(Trace.status, Trace.total_cost_usd).filter(
        Trace.project_id == project_id,
        Trace.started_at >= start,
        Trace.started_at < now,
    ).all()
    previous_rows = db.query(Trace.status, Trace.total_cost_usd).filter(
        Trace.project_id == project_id,
        Trace.started_at >= previous_start,
        Trace.started_at < start,
    ).all()

    def _trace_stats(rows: list[tuple[str | None, float | None]]) -> dict[str, float]:
        total = len(rows)
        successes = sum(
            1
            for status, _ in rows
            if (status or "").lower() not in _ERROR_STATUSES | _RUNNING_STATUSES
        )
        return {
            "traces": float(total),
            "success_rate": (successes / total * 100) if total else 0.0,
            "cost": float(sum(cost or 0 for _, cost in rows)),
        }

    current = _trace_stats(current_rows)
    previous = _trace_stats(previous_rows)

    token_rows = token_summary_rows(db, project_id, now - _TOKEN_WINDOWS["1m"][0], now)
    cost_rows = cost_summary_rows(db, project_id, now - _TOKEN_WINDOWS["1m"][0], now)
    llm_rows = llm_summary_rows(db, project_id, now - _LLM_WINDOWS["1m"][0], now)
    tool_rows = tool_summary_rows(db, project_id, now - _TOOL_WINDOWS["1m"][0], now)
    trace_rows_by_window = {
        window: trace_window_rows(db, project_id, now - window_start, now)
        for window, (window_start, _) in _TRACE_WINDOWS.items()
    }

    root_durations = [
        row[0]
        for row in db.query(Span.duration_ms)
        .join(Trace, Trace.id == Span.trace_id)
        .filter(
            Trace.project_id == project_id,
            Span.timestamp >= start,
            or_(Span.id == Span.root_span_id, Span.parent_span_id.is_(None)),
        )
        .all()
    ]

    trace_rows = db.query(Trace.started_at, Trace.status).filter(
        Trace.project_id == project_id, Trace.started_at >= start, Trace.started_at < now
    ).all()
    bucket_format = "%Y-%m-%dT%H:00:00Z" if period == "24h" else "%Y-%m-%dT00:00:00Z"
    activity: dict[str, dict[str, Any]] = defaultdict(lambda: {"traces": 0, "errors": 0})
    for started_at, trace_status in trace_rows:
        if started_at is None:
            continue
        if started_at.tzinfo is None:
            started_at = started_at.replace(tzinfo=timezone.utc)
        bucket = started_at.astimezone(timezone.utc).strftime(bucket_format)
        activity[bucket]["traces"] += 1
        if (trace_status or "").lower() in _ERROR_STATUSES:
            activity[bucket]["errors"] += 1

    model_rows = (
        db.query(Span.model, func.sum(Span.cost_usd))
        .join(Trace, Trace.id == Span.trace_id)
        .filter(Trace.project_id == project_id, Span.timestamp >= start, Span.model.is_not(None))
        .group_by(Span.model)
        .order_by(func.sum(Span.cost_usd).desc())
        .limit(8)
        .all()
    )

    agent_spans = (
        db.query(Span.agent_name, Span.trace_id, Span.duration_ms, Span.error)
        .join(Trace, Trace.id == Span.trace_id)
        .filter(Trace.project_id == project_id, Span.timestamp >= start, Span.agent_name.is_not(None))
        .all()
    )
    agents: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"trace_ids": set(), "durations": [], "span_count": 0, "errors": 0}
    )
    for agent_name, trace_id, duration_ms, error in agent_spans:
        item = agents[agent_name]
        item["trace_ids"].add(trace_id)
        item["span_count"] += 1
        item["durations"].append(duration_ms)
        item["errors"] += int(error is not None)

    agent_items = sorted(
        (
            {
                "name": name,
                "traces": len(values["trace_ids"]),
                "error_rate": values["errors"] / values["span_count"] * 100 if values["span_count"] else 0,
                "p95_duration_ms": percentile(values["durations"], 0.95),
            }
            for name, values in agents.items()
        ),
        key=lambda item: item["traces"],
        reverse=True,
    )[:8]

    total_traces = int(current["traces"])
    error_traces = sum(1 for _, status in trace_rows if (status or "").lower() in _ERROR_STATUSES)
    success_traces = sum(
        1
        for _, status in trace_rows
        if (status or "").lower() not in _ERROR_STATUSES | _RUNNING_STATUSES
    )
    running_traces = max(0, total_traces - error_traces - success_traces)
    token_analytics = {
        window: build_token_window(
            token_rows,
            now - window_start,
            now,
            bucket_size,
        )
        for window, (window_start, bucket_size) in _TOKEN_WINDOWS.items()
    }
    cost_analytics = {
        window: build_cost_window(
            cost_rows,
            now - window_start,
            now,
            bucket_size,
        )
        for window, (window_start, bucket_size) in _TOKEN_WINDOWS.items()
    }
    llm_analytics = {
        window: build_llm_window(
            llm_rows,
            now - window_start,
            now,
            bucket_size,
        )
        for window, (window_start, bucket_size) in _LLM_WINDOWS.items()
    }
    tool_analytics = {
        window: build_tool_window(
            tool_rows,
            now - window_start,
            now,
        )
        for window, (window_start, _) in _TOOL_WINDOWS.items()
    }
    trace_analytics = {}
    for window, (window_start, bucket_size) in _TRACE_WINDOWS.items():
        trace_analytics[window] = build_trace_window(
            trace_rows_by_window[window],
            now - window_start,
            now,
            bucket_size,
        )

    return {
        "period": period,
        "generated_at": iso(now),
        "kpis": {
            "total_traces": total_traces,
            "success_rate": current["success_rate"],
            "total_cost_usd": current["cost"],
            "root_p95_duration_ms": percentile(root_durations, 0.95),
            "deltas": {
                "total_traces": delta(current["traces"], previous["traces"]),
                "success_rate": delta(current["success_rate"], previous["success_rate"]),
                "total_cost_usd": delta(current["cost"], previous["cost"]),
            },
        },
        "activity": [
            {"bucket": bucket, **values} for bucket, values in sorted(activity.items())
        ],
        "cost_by_model": [
            {"model": model, "cost_usd": float(cost or 0)} for model, cost in model_rows
        ],
        "reliability": {
            "success": success_traces,
            "error": error_traces,
            "running": running_traces,
        },
        "token_analytics": token_analytics,
        "cost_analytics": cost_analytics,
        "llm_analytics": llm_analytics,
        "tool_analytics": tool_analytics,
        "trace_analytics": trace_analytics,
        "agents": agent_items,
    }
