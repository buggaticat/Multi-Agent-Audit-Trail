"""
SQLAlchemy ORM models for AuditAgent.

Tables
------
traces  — one row per logical trace (workflow run)
spans   — one row per span; hash-chained for tamper evidence
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from database.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ── Trace ──────────────────────────────────────────────────────────────────────

class Trace(Base):
    """
    Top-level container for a single workflow run.

    Closed by the ingest layer when the span whose span_id matches
    root_span_id arrives with an ended_at timestamp — not by span type,
    so multiple task-type spans in one trace don't accidentally close it early.
    """
    __tablename__ = "traces"

    id:              Mapped[str]            = mapped_column(String(36), primary_key=True)
    project_id:      Mapped[str]            = mapped_column(String(36), nullable=False, index=True)

    # Human-readable label — taken from the root span name.
    name:            Mapped[Optional[str]]  = mapped_column(String(255), nullable=True)

    # The span_id of the root task span. The ingest layer closes the trace
    # when it sees a span with this ID ending, not by matching span_type.
    root_span_id:    Mapped[Optional[str]]  = mapped_column(String(36), nullable=True, index=True)

    model:           Mapped[Optional[str]]  = mapped_column(String(128), nullable=True)
    started_at:      Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at:        Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Running totals updated on every span upsert.
    total_tokens:    Mapped[Optional[int]]   = mapped_column(Integer, nullable=True, default=0)
    total_cost_usd:  Mapped[Optional[float]] = mapped_column(Float, nullable=True, default=0.0)

    # "running" | "completed" | "error" | "cancelled" | etc.
    status:          Mapped[str]             = mapped_column(String(32), nullable=False, default="running")

    created_at:      Mapped[datetime]        = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )

    # Relationships
    spans: Mapped[list[Span]] = relationship("Span", back_populates="trace", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Trace id={self.id!r} status={self.status!r}>"


# ── Span ───────────────────────────────────────────────────────────────────────

class Span(Base):
    """
    One unit of work within a trace.

    Hash-chained: each row stores the SHA-256 of (prev_hash + canonical JSON
    of this span) so the chain can be verified offline.
    """
    __tablename__ = "spans"

    id:             Mapped[str]            = mapped_column(String(36), primary_key=True)
    trace_id:       Mapped[str]            = mapped_column(
        String(36), ForeignKey("traces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    parent_span_id: Mapped[Optional[str]]  = mapped_column(String(36), nullable=True, index=True)

    # Mirrors Span.root_span_id from the SDK — used by ingest to close the trace.
    root_span_id:   Mapped[Optional[str]]  = mapped_column(String(36), nullable=True, index=True)

    # Populated from span.metadata["agent_name"] or ["agent_id"] by ingest.
    agent_name:     Mapped[Optional[str]]  = mapped_column(String(128), nullable=True)
    name:           Mapped[Optional[str]]  = mapped_column(String(255), nullable=True)
    model:          Mapped[Optional[str]]  = mapped_column(String(128), nullable=True)

    # span_type value string: "task" | "function" | "llm" | "tool" | "reasoning" | "compaction"
    event_type:     Mapped[str]            = mapped_column(String(32), nullable=False)

    timestamp:      Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms:    Mapped[Optional[float]]    = mapped_column(Float, nullable=True)

    # Payload columns — JSON for flexibility.
    input:          Mapped[Optional[Any]]  = mapped_column(JSON, nullable=True)
    output:         Mapped[Optional[Any]]  = mapped_column(JSON, nullable=True)
    reasoning:      Mapped[Optional[str]]  = mapped_column(Text, nullable=True)
    error:          Mapped[Optional[Any]]  = mapped_column(JSON, nullable=True)
    metadata_:      Mapped[Optional[Any]]  = mapped_column("metadata", JSON, nullable=True)
    tool_calls:     Mapped[Optional[Any]]  = mapped_column(JSON, nullable=True)
    # Token / cost accounting.
    input_tokens:   Mapped[Optional[int]]   = mapped_column(Integer, nullable=True)
    output_tokens:  Mapped[Optional[int]]   = mapped_column(Integer, nullable=True)
    token_count:    Mapped[Optional[int]]   = mapped_column(Integer, nullable=True)
    cost_usd:       Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    stop_reason:    Mapped[Optional[str]]  = mapped_column(String(64), nullable=True)

    # Hash chain fields.
    prev_hash:      Mapped[Optional[str]]  = mapped_column(String(64), nullable=True)
    hash:           Mapped[Optional[str]]  = mapped_column(String(64), nullable=True, index=True)

    created_at:     Mapped[datetime]       = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )

    # Relationships
    trace: Mapped[Trace] = relationship("Trace", back_populates="spans")

    def __repr__(self) -> str:
        return f"<Span id={self.id!r} type={self.event_type!r}>"
