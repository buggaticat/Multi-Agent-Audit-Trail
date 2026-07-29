from __future__ import annotations

import csv
import io
import json
import sqlite3
import tempfile
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from backend.chatbot.security.masking import sanitize_for_llm
from backend.api.observability_common import (
    delete_temp_file,
    depths,
    iso,
    period_start,
    status_for_span,
    summary,
    tool_calls,
    utcnow,
)
from database.database import get_db
from database.db_models import Span, Trace

router = APIRouter(tags=["logs"])


@router.get("/logs")
def list_logs(
    project_id: str = Query(min_length=1, max_length=128),
    search: str = Query(default="", max_length=300),
    event_type: str | None = Query(default=None, max_length=64),
    period: str = Query(default="24h", pattern="^(1h|24h|7d|30d|all)$"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    query = db.query(Span, Trace.status).join(Trace, Trace.id == Span.trace_id).filter(
        Trace.project_id == project_id
    )
    if period != "all":
        query = query.filter(Span.timestamp >= period_start(period))
    if event_type:
        query = query.filter(Span.event_type == event_type)
    if search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Span.id.ilike(term),
                Span.trace_id.ilike(term),
                Span.name.ilike(term),
                Span.model.ilike(term),
                Span.agent_name.ilike(term),
            )
        )

    total = query.count()
    trace_count = query.with_entities(func.count(func.distinct(Span.trace_id))).scalar() or 0
    results = query.order_by(Span.timestamp.asc(), Span.id.asc()).offset(offset).limit(limit).all()
    spans = [result[0] for result in results]
    span_depths = depths(spans)

    items = []
    for span, trace_status in results:
        metadata = span.metadata_ if isinstance(span.metadata_, dict) else {}
        items.append(
            {
                "id": span.id,
                "trace_id": span.trace_id,
                "parent_span_id": span.parent_span_id,
                "depth": span_depths.get(span.id, 0),
                "name": span.name or "Unnamed span",
                "event_type": span.event_type,
                "agent_name": span.agent_name or "Unassigned",
                "model": span.model,
                "started_at": iso(span.timestamp),
                "duration_ms": span.duration_ms,
                "cost_usd": span.cost_usd,
                "status": status_for_span(span, trace_status),
                "input": span.input,
                "output": span.output,
                "tool_calls": tool_calls(span),
                "input_tokens": span.input_tokens,
                "output_tokens": span.output_tokens,
                "token_count": span.token_count,
                "stop_reason": span.stop_reason,
                "reasoning": span.reasoning,
                "summary": summary(span),
                "error": span.error,
                "metadata": sanitize_for_llm(metadata),
            }
        )

    return {
        "items": items,
        "total": total,
        "trace_count": trace_count,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(items) < total,
        "generated_at": iso(utcnow()),
    }


@router.get("/logs/export")
def export_logs(
    project_id: str = Query(min_length=1, max_length=128),
    search: str = Query(default="", max_length=300),
    event_type: str | None = Query(default=None, max_length=64),
    period: str = Query(default="24h", pattern="^(1h|24h|7d|30d|all)$"),
    format: str = Query(default="json", pattern="^(json|csv|sqlite)$"),
    db: Session = Depends(get_db),
) -> Response:
    payload = list_logs(
        project_id=project_id,
        search=search,
        event_type=event_type,
        period=period,
        limit=500,
        offset=0,
        db=db,
    )
    items = payload["items"]

    if format == "json":
        data = json.dumps(items, ensure_ascii=False, indent=2, default=str).encode("utf-8")
        return Response(
            content=data,
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="auditagent-logs.json"'},
        )

    if format == "csv":
        buffer = io.StringIO()
        fieldnames = list(items[0].keys()) if items else [
            "id",
            "trace_id",
            "parent_span_id",
            "depth",
            "name",
            "event_type",
            "agent_name",
            "model",
            "started_at",
            "duration_ms",
            "cost_usd",
            "status",
            "input",
            "output",
            "tool_calls",
            "input_tokens",
            "output_tokens",
            "token_count",
            "stop_reason",
            "reasoning",
            "summary",
            "error",
            "metadata",
        ]
        writer = csv.DictWriter(buffer, fieldnames=fieldnames)
        writer.writeheader()
        for item in items:
            row = dict(item)
            for key, value in list(row.items()):
                if isinstance(value, (dict, list)):
                    row[key] = json.dumps(value, ensure_ascii=False, default=str)
            if row.get("error") is None:
                row["error"] = ""
            if row.get("metadata") is None:
                row["metadata"] = "{}"
            writer.writerow(row)
        return Response(
            content=buffer.getvalue().encode("utf-8-sig"),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="auditagent-logs.csv"'},
        )

    with tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False) as tmp:
        temp_path = tmp.name

    connection = sqlite3.connect(temp_path)
    try:
        connection.execute(
            """
            CREATE TABLE logs (
                id TEXT,
                trace_id TEXT,
                parent_span_id TEXT,
                depth INTEGER,
                name TEXT,
                event_type TEXT,
                agent_name TEXT,
                model TEXT,
                started_at TEXT,
                duration_ms INTEGER,
                cost_usd REAL,
                status TEXT,
                input TEXT,
                output TEXT,
                tool_calls TEXT,
                input_tokens INTEGER,
                output_tokens INTEGER,
                token_count INTEGER,
                stop_reason TEXT,
                reasoning TEXT,
                summary TEXT,
                error TEXT,
                metadata TEXT
            )
            """
        )
        for item in items:
            connection.execute(
                """
                INSERT INTO logs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item.get("id"),
                    item.get("trace_id"),
                    item.get("parent_span_id"),
                    item.get("depth"),
                    item.get("name"),
                    item.get("event_type"),
                    item.get("agent_name"),
                    item.get("model"),
                    item.get("started_at"),
                    item.get("duration_ms"),
                    item.get("cost_usd"),
                    item.get("status"),
                    json.dumps(item.get("input"), ensure_ascii=False, default=str) if isinstance(item.get("input"), (dict, list)) else item.get("input"),
                    json.dumps(item.get("output"), ensure_ascii=False, default=str) if isinstance(item.get("output"), (dict, list)) else item.get("output"),
                    json.dumps(item.get("tool_calls"), ensure_ascii=False, default=str) if isinstance(item.get("tool_calls"), (dict, list)) else item.get("tool_calls"),
                    item.get("input_tokens"),
                    item.get("output_tokens"),
                    item.get("token_count"),
                    item.get("stop_reason"),
                    item.get("reasoning"),
                    item.get("summary"),
                    json.dumps(item.get("error"), ensure_ascii=False, default=str) if item.get("error") is not None else None,
                    json.dumps(item.get("metadata"), ensure_ascii=False, default=str) if isinstance(item.get("metadata"), (dict, list)) else item.get("metadata"),
                ),
            )
        connection.commit()
    finally:
        connection.close()

    with open(temp_path, "rb") as handle:
        content = handle.read()

    return Response(
        content=content,
        media_type="application/x-sqlite3",
        headers={"Content-Disposition": 'attachment; filename="auditagent-logs.sqlite"'},
        background=BackgroundTask(delete_temp_file, temp_path),
    )


@router.post("/logs/export")
async def export_rows(request: Request) -> Response:
    body = await request.json()
    rows = body.get("rows") if isinstance(body, dict) else None
    format = body.get("format") if isinstance(body, dict) else None
    if not isinstance(rows, list) or format not in {"json", "csv", "sqlite"}:
        return Response(content=b'{"detail":"Invalid export request."}', media_type="application/json", status_code=400)

    if format == "json":
        return Response(
            content=json.dumps(rows, ensure_ascii=False, indent=2, default=str).encode("utf-8"),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="auditagent-logs.json"'},
        )
    if format == "csv":
        buffer = io.StringIO()
        fieldnames = list(rows[0].keys()) if rows else []
        writer = csv.DictWriter(buffer, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
        return Response(
            content=buffer.getvalue().encode("utf-8-sig"),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="auditagent-logs.csv"'},
        )

    with tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False) as tmp:
        temp_path = tmp.name
    connection = sqlite3.connect(temp_path)
    try:
        columns = list(rows[0].keys()) if rows else []
        column_sql = ", ".join(f'"{column}" TEXT' for column in columns) or "id TEXT"
        connection.execute(f"CREATE TABLE logs ({column_sql})")
        placeholders = ", ".join(["?"] * len(columns))
        for row in rows:
            values = [
                json.dumps(row.get(column), ensure_ascii=False, default=str) if isinstance(row.get(column), (dict, list)) else row.get(column)
                for column in columns
            ]
            connection.execute(f"INSERT INTO logs VALUES ({placeholders})", values)
        connection.commit()
    finally:
        connection.close()
    with open(temp_path, "rb") as handle:
        content = handle.read()
    return Response(
        content=content,
        media_type="application/x-sqlite3",
        headers={"Content-Disposition": 'attachment; filename="auditagent-logs.sqlite"'},
        background=BackgroundTask(delete_temp_file, temp_path),
    )
