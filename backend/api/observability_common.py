from __future__ import annotations

import math
import os
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

from sqlalchemy.orm import Session

from database.db_models import Span, Trace

_ERROR_STATUSES = {"error", "failed", "cancelled"}
_RUNNING_STATUSES = {"running", "pending"}
_PERIOD_WINDOWS = {
    "1h": (timedelta(hours=1), timedelta(minutes=5)),
    "1d": (timedelta(days=1), timedelta(hours=1)),
    "1m": (timedelta(days=30), timedelta(days=1)),
    "24h": (timedelta(hours=24), timedelta(hours=1)),
    "7d": (timedelta(days=7), timedelta(days=1)),
    "30d": (timedelta(days=30), timedelta(days=1)),
}
_TOKEN_WINDOWS = {window: _PERIOD_WINDOWS[window] for window in ("1h", "1d", "1m")}
_TRACE_WINDOWS = _TOKEN_WINDOWS
_LLM_WINDOWS = _TOKEN_WINDOWS
_TOOL_WINDOWS = _TOKEN_WINDOWS


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def status_for_span(span: Span, _: str | None) -> str:
    if span.error:
        return "error"
    if span.duration_ms is None:
        return "running"
    return "success"


def summary(span: Span) -> str:
    if isinstance(span.error, dict):
        return str(span.error.get("message") or span.error.get("type") or "Span failed")
    if span.reasoning:
        return span.reasoning
    if span.stop_reason:
        return f"Stopped with reason: {span.stop_reason}"
    return span.name or "Recorded span"


def tool_calls(span: Span) -> list[Any]:
    metadata = span.metadata_ if isinstance(span.metadata_, dict) else {}
    output = span.output if isinstance(span.output, dict) else {}
    stored_tool_calls = span.tool_calls if isinstance(getattr(span, "tool_calls", None), list) else None
    calls: list[Any] = []

    seen: set[str] = set()

    def _append(call: dict[str, Any]) -> None:
        marker = repr(call)
        if marker not in seen:
            seen.add(marker)
            calls.append(call)

    if isinstance(stored_tool_calls, list) and stored_tool_calls:
        for call in stored_tool_calls:
            if isinstance(call, dict):
                _append(call)
            else:
                _append({"value": call})

    if isinstance(output, dict):
        raw_calls = output.get("tool_calls")
        if isinstance(raw_calls, list) and raw_calls:
            for call in raw_calls:
                if isinstance(call, dict):
                    _append(call)
                else:
                    _append({"value": call})
        else:
            tool_names = output.get("tool_names")
            if isinstance(tool_names, list):
                for name in tool_names:
                    if name is not None:
                        _append({"name": str(name)})

    tool_name = metadata.get("tool_name")
    if tool_name:
        call: dict[str, Any] = {"name": str(tool_name)}
        tool_call_id = metadata.get("tool_call_id")
        if tool_call_id:
            call["id"] = str(tool_call_id)
        _append(call)

    return calls


def depths(rows: Iterable[Span]) -> dict[str, int]:
    parent_by_id = {row.id: row.parent_span_id for row in rows}
    cache: dict[str, int] = {}

    def depth(span_id: str, seen: set[str] | None = None) -> int:
        if span_id in cache:
            return cache[span_id]
        seen = seen or set()
        parent_id = parent_by_id.get(span_id)
        if not parent_id or parent_id not in parent_by_id or parent_id in seen:
            cache[span_id] = 0
        else:
            cache[span_id] = min(12, 1 + depth(parent_id, seen | {span_id}))
        return cache[span_id]

    for row_id in parent_by_id:
        depth(row_id)
    return cache


def percentile(values: Iterable[float | None], pct: float) -> float:
    ordered = sorted(float(value) for value in values if value is not None)
    if not ordered:
        return 0.0
    index = max(0, math.ceil(pct * len(ordered)) - 1)
    return ordered[index]


def period_window(period: str) -> tuple[timedelta, timedelta]:
    return _PERIOD_WINDOWS[period]


def period_start(period: str, now: datetime | None = None) -> datetime:
    return (now or utcnow()) - period_window(period)[0]


def delta(current: float, previous: float) -> float | None:
    if previous == 0:
        return None if current == 0 else 100.0
    return ((current - previous) / previous) * 100


def delete_temp_file(path: str) -> None:
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def align_bucket_start(value: datetime, bucket_size: timedelta) -> datetime:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    value = value.astimezone(timezone.utc)
    seconds = max(1, int(bucket_size.total_seconds()))
    aligned = int(value.timestamp()) // seconds * seconds
    return datetime.fromtimestamp(aligned, tz=timezone.utc)


def token_summary_rows(
    db: Session, project_id: str, start: datetime, end: datetime
) -> list[tuple[datetime | None, int | None, int | None, int | None]]:
    return (
        db.query(Span.timestamp, Span.input_tokens, Span.output_tokens, Span.token_count)
        .join(Trace, Trace.id == Span.trace_id)
        .filter(
            Trace.project_id == project_id,
            Span.timestamp >= start,
            Span.timestamp < end,
        )
        .all()
    )


def build_token_window(
    rows: list[tuple[datetime | None, int | None, int | None, int | None]],
    start: datetime,
    end: datetime,
    bucket_size: timedelta,
) -> dict[str, Any]:
    bucket_start = align_bucket_start(start, bucket_size)
    buckets: dict[str, dict[str, int]] = {}
    cursor = bucket_start
    while cursor < end:
        key = iso(cursor) or ""
        buckets[key] = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
        cursor += bucket_size

    summary = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
    for timestamp, input_tokens, output_tokens, token_count in rows:
        if timestamp is None:
            continue
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        timestamp = timestamp.astimezone(timezone.utc)
        if timestamp < start or timestamp >= end:
            continue
        bucket_key = iso(align_bucket_start(timestamp, bucket_size)) or ""
        bucket = buckets.setdefault(bucket_key, {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0})
        input_value = int(input_tokens or 0)
        output_value = int(output_tokens or 0)
        total_value = int(token_count if token_count is not None else input_value + output_value)
        bucket["input_tokens"] += input_value
        bucket["output_tokens"] += output_value
        bucket["total_tokens"] += total_value
        summary["input_tokens"] += input_value
        summary["output_tokens"] += output_value
        summary["total_tokens"] += total_value

    series = [{"bucket": bucket, **values} for bucket, values in sorted(buckets.items())]
    return {"summary": summary, "series": series}


def cost_summary_rows(db: Session, project_id: str, start: datetime, end: datetime) -> list[tuple[datetime | None, float | None]]:
    return (
        db.query(Span.timestamp, Span.cost_usd)
        .join(Trace, Trace.id == Span.trace_id)
        .filter(
            Trace.project_id == project_id,
            Span.timestamp >= start,
            Span.timestamp < end,
        )
        .all()
    )


def build_cost_window(
    rows: list[tuple[datetime | None, float | None]],
    start: datetime,
    end: datetime,
    bucket_size: timedelta,
) -> dict[str, Any]:
    bucket_start = align_bucket_start(start, bucket_size)
    buckets: dict[str, dict[str, float]] = {}
    cursor = bucket_start
    while cursor < end:
        key = iso(cursor) or ""
        buckets[key] = {"cost_usd": 0.0}
        cursor += bucket_size

    summary = {"cost_usd": 0.0}
    for timestamp, cost_usd in rows:
        if timestamp is None:
            continue
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        timestamp = timestamp.astimezone(timezone.utc)
        if timestamp < start or timestamp >= end:
            continue
        bucket_key = iso(align_bucket_start(timestamp, bucket_size)) or ""
        bucket = buckets.setdefault(bucket_key, {"cost_usd": 0.0})
        value = float(cost_usd or 0)
        bucket["cost_usd"] += value
        summary["cost_usd"] += value

    series = [{"bucket": bucket, **values} for bucket, values in sorted(buckets.items())]
    return {"summary": summary, "series": series}


def llm_summary_rows(
    db: Session,
    project_id: str,
    start: datetime,
    end: datetime,
) -> list[tuple[datetime | None, float | None]]:
    return (
        db.query(Span.timestamp, Span.duration_ms)
        .join(Trace, Trace.id == Span.trace_id)
        .filter(
            Trace.project_id == project_id,
            Span.timestamp >= start,
            Span.timestamp < end,
            Span.event_type == "llm",
        )
        .all()
    )


def tool_summary_rows(
    db: Session,
    project_id: str,
    start: datetime,
    end: datetime,
) -> list[tuple[str | None, datetime | None, float | None, Any]]:
    return (
        db.query(Span.name, Span.timestamp, Span.duration_ms, Span.error)
        .join(Trace, Trace.id == Span.trace_id)
        .filter(
            Trace.project_id == project_id,
            Span.timestamp >= start,
            Span.timestamp < end,
            Span.event_type == "tool",
        )
        .all()
    )


def build_llm_window(
    rows: list[tuple[datetime | None, float | None]],
    start: datetime,
    end: datetime,
    bucket_size: timedelta,
) -> dict[str, Any]:
    bucket_start = align_bucket_start(start, bucket_size)
    buckets: dict[str, dict[str, float]] = {}
    cursor = bucket_start
    while cursor < end:
        key = iso(cursor) or ""
        buckets[key] = {"call_count": 0.0, "latency_total_ms": 0.0, "latency_samples": 0.0}
        cursor += bucket_size

    summary = {"call_count": 0.0, "latency_total_ms": 0.0, "latency_samples": 0.0}
    for timestamp, duration_ms in rows:
        if timestamp is None:
            continue
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        timestamp = timestamp.astimezone(timezone.utc)
        if timestamp < start or timestamp >= end:
            continue
        bucket_key = iso(align_bucket_start(timestamp, bucket_size)) or ""
        bucket = buckets.setdefault(
            bucket_key,
            {"call_count": 0.0, "latency_total_ms": 0.0, "latency_samples": 0.0},
        )
        bucket["call_count"] += 1
        summary["call_count"] += 1
        if duration_ms is not None:
            value = float(duration_ms)
            bucket["latency_total_ms"] += value
            bucket["latency_samples"] += 1
            summary["latency_total_ms"] += value
            summary["latency_samples"] += 1

    series = []
    for bucket, values in sorted(buckets.items()):
        latency_samples = int(values["latency_samples"])
        series.append(
            {
                "bucket": bucket,
                "call_count": int(values["call_count"]),
                "avg_latency_ms": (values["latency_total_ms"] / latency_samples) if latency_samples else 0.0,
            }
        )
    return {
        "summary": {
            "call_count": int(summary["call_count"]),
            "avg_latency_ms": (summary["latency_total_ms"] / int(summary["latency_samples"])) if summary["latency_samples"] else 0.0,
        },
        "series": series,
    }


def build_tool_window(
    rows: list[tuple[str | None, datetime | None, float | None, Any]],
    start: datetime,
    end: datetime,
) -> dict[str, Any]:
    tools: dict[str, dict[str, float]] = defaultdict(
        lambda: {"run_count": 0.0, "error_count": 0.0, "latency_total_ms": 0.0, "latency_samples": 0.0}
    )

    for tool_name, timestamp, duration_ms, error in rows:
        if timestamp is None:
            continue
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        timestamp = timestamp.astimezone(timezone.utc)
        if timestamp < start or timestamp >= end:
            continue
        name = (tool_name or "Unnamed tool").strip() or "Unnamed tool"
        item = tools[name]
        item["run_count"] += 1
        item["error_count"] += int(error is not None)
        if duration_ms is not None:
            item["latency_total_ms"] += float(duration_ms)
            item["latency_samples"] += 1

    series = []
    for name, values in sorted(tools.items(), key=lambda item: (-item[1]["run_count"], item[0]))[:5]:
        run_count = int(values["run_count"])
        latency_samples = int(values["latency_samples"])
        series.append(
            {
                "tool_name": name,
                "run_count": run_count,
                "error_rate": (values["error_count"] / run_count * 100) if run_count else 0.0,
                "avg_latency_ms": (values["latency_total_ms"] / latency_samples) if latency_samples else 0.0,
            }
        )

    return {"series": series}


def trace_window_rows(
    db: Session,
    project_id: str,
    start: datetime,
    end: datetime,
) -> list[tuple[datetime | None, datetime | None, str | None]]:
    return (
        db.query(Trace.started_at, Trace.ended_at, Trace.status)
        .filter(
            Trace.project_id == project_id,
            Trace.started_at >= start,
            Trace.started_at < end,
        )
        .all()
    )


def build_trace_window(
    rows: list[tuple[datetime | None, datetime | None, str | None]],
    start: datetime,
    end: datetime,
    bucket_size: timedelta,
) -> dict[str, Any]:
    bucket_start = align_bucket_start(start, bucket_size)
    buckets: dict[str, dict[str, float]] = {}
    cursor = bucket_start
    while cursor < end:
        key = iso(cursor) or ""
        buckets[key] = {"trace_count": 0.0, "latency_total_ms": 0.0, "latency_samples": 0.0, "error_count": 0.0}
        cursor += bucket_size

    for started_at, ended_at, status in rows:
        if started_at is None:
            continue
        if started_at.tzinfo is None:
            started_at = started_at.replace(tzinfo=timezone.utc)
        started_at = started_at.astimezone(timezone.utc)
        if started_at < start or started_at >= end:
            continue

        bucket_key = iso(align_bucket_start(started_at, bucket_size)) or ""
        bucket = buckets.setdefault(
            bucket_key,
            {"trace_count": 0.0, "latency_total_ms": 0.0, "latency_samples": 0.0, "error_count": 0.0},
        )
        bucket["trace_count"] += 1
        if (status or "").lower() in _ERROR_STATUSES:
            bucket["error_count"] += 1
        if ended_at is not None:
            if ended_at.tzinfo is None:
                ended_at = ended_at.replace(tzinfo=timezone.utc)
            latency_ms = max(0.0, (ended_at.astimezone(timezone.utc) - started_at).total_seconds() * 1000)
            bucket["latency_total_ms"] += latency_ms
            bucket["latency_samples"] += 1

    series = []
    for bucket, values in sorted(buckets.items()):
        trace_count = int(values["trace_count"])
        latency_samples = int(values["latency_samples"])
        series.append(
            {
                "bucket": bucket,
                "trace_count": trace_count,
                "avg_latency_ms": (values["latency_total_ms"] / latency_samples) if latency_samples else 0.0,
                "error_rate": (values["error_count"] / trace_count * 100) if trace_count else 0.0,
            }
        )
    return {"series": series}


def build_activity_window(
    rows: list[tuple[datetime | None, str | None]],
    start: datetime,
    end: datetime,
    bucket_size: timedelta,
) -> list[dict[str, Any]]:
    buckets: dict[str, dict[str, int]] = {}

    for started_at, trace_status in rows:
        if started_at is None:
            continue
        if started_at.tzinfo is None:
            started_at = started_at.replace(tzinfo=timezone.utc)
        started_at = started_at.astimezone(timezone.utc)
        if started_at < start or started_at >= end:
            continue

        bucket_key = iso(align_bucket_start(started_at, bucket_size)) or ""
        bucket = buckets.setdefault(bucket_key, {"traces": 0, "errors": 0})
        bucket["traces"] += 1
        if (trace_status or "").lower() in _ERROR_STATUSES:
            bucket["errors"] += 1

    return [{"bucket": bucket, **values} for bucket, values in sorted(buckets.items())]
