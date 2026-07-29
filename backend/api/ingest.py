import hashlib
import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
 
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
 
# Internal imports — adjust paths to match your project layout.
from database.database import get_db
from database.db_models import (
    Span as SpanRow,
    Trace,
)
 
logger   = logging.getLogger("auditagent.ingest")
router   = APIRouter()
 
# ── Simple env-var API key auth ───────────────────────────────────────────────
# For v1: set AUDITAGENT_INGEST_KEY in the environment.
# The SDK sends this as "Authorization: Bearer <key>".
# Replace with DB lookup when you add multi-user support.
_INGEST_KEY = os.environ.get("AUDITAGENT_INGEST_KEY", "")
 
 
def _authenticate(request: Request) -> None:
    """Raise 401 if the bearer token does not match the configured ingest key."""
    if not _INGEST_KEY:
        # No key configured — open access (dev mode only, never in production).
        return
    auth = request.headers.get('Authorization', "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token.")
    token = auth[len("Bearer "):]
    # Constant-time comparison to prevent timing attacks.
    if not _safe_compare(token, _INGEST_KEY):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key.") 

 
 
def _safe_compare(a: str, b: str) -> bool:
    """Constant-time string comparison."""
    import hmac
     # encode() encodes the string, using UTF-8 by def
    return hmac.compare_digest(a.encode(), b.encode())
 
 
# ── Pydantic request models ───────────────────────────────────────────────────
 
class SpanErrorPayload(BaseModel):
    message:   str
    type:      str
    traceback: Optional[str] = None
 
class SpanPayload(BaseModel):
    span_id:        str
    trace_id:       str
    parent_span_id: Optional[str]             = None
    root_span_id:   Optional[str]             = None
    name:           str
    span_type:      str
    model:          Optional[str]             = None
    started_at:     str                        # ISO-8601
    ended_at:       Optional[str]             = None
    duration_ms:    Optional[float]           = None
    input_data:     Optional[Dict[str, Any]] = None
    output:         Optional[Dict[str, Any]] = None
    reasoning:      Optional[str]             = None
    input_tokens:   Optional[int]             = None
    output_tokens:  Optional[int]             = None
    token_count:    Optional[int]             = None
    cost_usd:       Optional[float]           = None
    tool_calls:     List[Any]                 = Field(default_factory=list)
    stop_reason:    Optional[str]             = None
    attachments:    List[Any]                 = Field(default_factory=list)
    metadata:       Dict[str, Any]            = Field(default_factory=dict)
    error:          Optional[SpanErrorPayload] = None
 
 
class IngestRequest(BaseModel):
    project_id: str
    spans:      List[SpanPayload]
 
 
class IngestResponse(BaseModel):
    accepted: int
 
 
# ── Hash chain ────────────────────────────────────────────────────────────────
 
def _compute_hash(span_dict: dict, prev_hash: str) -> str:
    """SHA-256 of (prev_hash + canonical JSON of the span)."""
    json_str = json.dumps(span_dict, sort_keys = True, separators = (',', ':'))
    # adds prev_hash to create chronological dependency, 
    # ensuring that the entire sequence of data is immutable.
    content = prev_hash + json_str
    return hashlib.sha256(content.encode()).hexdigest()
 
 
def _get_prev_hash(trace_id: str, db: Session) -> str:
    """Return the hash of the most recent span in this trace, or empty string."""
    last = (
        db.query(SpanRow)
        .filter(SpanRow.trace_id == trace_id)
        .order_by(SpanRow.timestamp.desc())
        .first()
    )
    return last.hash if (last and last.hash) else ""
 
 
# ── Trace upsert ──────────────────────────────────────────────────────────────
 
def _upsert_trace(span: SpanPayload, project_id: str, db: Session) -> None:
    """
    Create the Trace row if it doesn't exist yet, or update running totals.
    Only root spans (no parent_span_id) trigger trace creation.
    """
    trace = db.query(Trace).filter(Trace.id == span.trace_id).first()
    if trace is not None and trace.project_id != project_id:
        raise ValueError("trace_id already belongs to a different project")
    if trace is None:
        trace = Trace(
            id         = span.trace_id,
            project_id = project_id,
            root_span_id = span.root_span_id,
            name       = span.name if not span.parent_span_id else None,
            model      = span.model,
            started_at = _parse_dt(span.started_at),
            status     = "running",
        )
        db.add(trace)
    elif span.root_span_id and span.span_id == span.root_span_id:
        # Child spans commonly arrive before the root ends. Fill the canonical
        # trace identity when the root is eventually delivered.
        trace.root_span_id = span.root_span_id
        trace.name = span.name
        trace.model = trace.model or span.model
        trace.started_at = _parse_dt(span.started_at) or trace.started_at
     # Update running totals.
    if span.token_count:
        trace.total_tokens = (trace.total_tokens or 0) + span.token_count
    if span.cost_usd:
        trace.total_cost_usd = (trace.total_cost_usd or 0.0) + span.cost_usd

    is_root_span = (
        span.root_span_id is not None
        and span.span_id == span.root_span_id
    )
    if is_root_span and span.ended_at:
        trace.ended_at = _parse_dt(span.ended_at)
        trace.status   = "error" if span.error else (span.stop_reason or "completed")
 
 
# ── Span write ────────────────────────────────────────────────────────────────
 
def _write_span(span: SpanPayload, prev_hash: str, db: Session) -> str:
    """Write one Span row and return its hash."""
    span_dict = span.model_dump()
    this_hash = _compute_hash(span_dict, prev_hash)
 
    row = SpanRow(
        id             = span.span_id,
        trace_id       = span.trace_id,
        parent_span_id = span.parent_span_id,
        root_span_id   = span.root_span_id,
        name           = span.name,
        model          = span.model,
        agent_name     = span.metadata.get("agent_name") or span.metadata.get("agent_id"),
        event_type     = span.span_type,
        timestamp      = _parse_dt(span.started_at),
        duration_ms    = span.duration_ms,
        reasoning      = span.reasoning,
        input          = span.input_data,
        output         = span.output,
        error          = span.error.model_dump() if span.error else None,
        metadata_      = span.metadata,
        input_tokens   = span.input_tokens,
        output_tokens  = span.output_tokens,
        token_count    = span.token_count,
        cost_usd       = span.cost_usd,
        stop_reason    = span.stop_reason,
        tool_calls     = span.tool_calls,
        prev_hash      = prev_hash,
        hash           = this_hash,
    )
    db.add(row)
    return this_hash
 
 
# ── Helpers ───────────────────────────────────────────────────────────────────
 
def _parse_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return datetime.now(timezone.utc)
 
# ── Route ─────────────────────────────────────────────────────────────────────
 
@router.post("/api/ingest", response_model=IngestResponse)
def ingest(
    request: Request,
    payload: IngestRequest,
    db:      Session = Depends(get_db),
) -> IngestResponse:
    """
    Receive a batch of spans from the SDK and write them to the database.
 
    Each span is processed independently — one bad span does not block the rest.
    The response returns the count of successfully written spans.
    """
    _authenticate(request)

    accepted = 0
    for span in payload.spans:
        try:
            prev_hash = _get_prev_hash(span.trace_id, db)
            _upsert_trace(span, payload.project_id, db)
            this_hash =  _write_span(span, prev_hash, db)
            db.commit()
            accepted += 1
        except Exception as exc:
            db.rollback()
            logger.error(
                "auditagent: failed to write span %s: %s",
                span.span_id, exc,
            )
    return IngestResponse(accepted=accepted)

