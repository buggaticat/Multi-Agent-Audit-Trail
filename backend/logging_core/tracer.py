import contextvars
import time
import uuid

from contextlib import contextmanager
from contextvars import Token
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional, Dict, Any
from uuid import UUID

_current_span: contextvars.ContextVar[Optional['Span']] = contextvars.ContextVar("current_span", default=None)

_LOGGABLE_FIELDS = {
    "model",
    "input_data",
    "output_data",
    "error",
    "reasoning",
    "metadata",
    "input_tokens",
    "output_tokens",
    "token_count",
    "cost_usd",
    "tool_calls",
    "stop_reason",
}

class SpanType(str, Enum):
    TASK       = "task"
    FUNCTION   = "function"
    LLM        = "llm"
    TOOL       = "tool"
    REASONING  = "reasoning"
    COMPACTION = "compaction"

@dataclass
class SpanError:
    message:   str
    type:      str
    traceback: Optional[str] = None

@dataclass
class Span:
    span_id:        UUID
    trace_id:       UUID
    name:           str
    span_type:      SpanType
    model:          Optional[str]           = None
    started_at:     datetime                = field(default_factory=lambda: datetime.now(timezone.utc))

    parent_span_id: Optional[UUID]          = None
    root_span_id:   Optional[UUID]          = None
    ended_at:       Optional[datetime]      = None
    input_data:     Optional[dict]          = None
    output_data:    Optional[dict]          = None
    error:          Optional[SpanError]     = None
    reasoning:      Optional[str]           = None
    metadata:       dict                    = field(default_factory=dict)
    input_tokens:   Optional[int]           = None
    output_tokens:  Optional[int]           = None
    token_count:    Optional[int]           = None
    cost_usd:       Optional[float]         = None
    tool_calls:     list                    = field(default_factory=list)
    stop_reason:    Optional[str]           = None
    duration_ms:    Optional[float]         = None

    _token:         Optional[Token]         = field(default=None, repr=False)
    _parent_span:   Optional[Any]           = field(default=None, repr=False)
    _time_counter:  float                   = field(default_factory=time.perf_counter)
    _tracer:        Optional[Any]           = field(default=None, repr=False)
    post_end_logs:  list                    = field(default_factory=list)

    def log(self, **kwargs):
        # ``output`` was used by the interceptors before the Span model was
        # standardised on ``output_data``.  Keep it as an input alias so older
        # integrations continue to record their result.
        if "output" in kwargs and "output_data" not in kwargs:
            kwargs["output_data"] = kwargs.pop("output")
        for key, value in kwargs.items():
            if key in _LOGGABLE_FIELDS:
                if hasattr(self, key):
                    if key == "metadata" and value is not None:
                        merged = dict(self.metadata or {})
                        merged.update(value)
                        self.metadata = merged
                    else:
                        setattr(self, key, value)

    def post_end_log(self, **kwargs):
        """
        Record a late update after span end and optionally apply it to loggable fields.
        This keeps an audit trail of post-end mutations.
        """
        applied = {}
        for key, value in kwargs.items():
            if key in _LOGGABLE_FIELDS and hasattr(self, key):
                setattr(self, key, value)
                applied[key] = value

        self.post_end_logs.append(
            {
                "logged_at": datetime.now(timezone.utc).isoformat(),
                "applied_fields": list(applied.keys()),
                "payload": applied,
            }
        )
        
    def end(self):
        if self.ended_at is not None:
            return
        self.ended_at = datetime.now(timezone.utc)
        self.duration_ms = round((time.perf_counter() - self._time_counter) * 1000, 2)

        # Explicit parent restoration is robust when sibling spans overlap or
        # finish out of creation order. ContextVar.reset(token) can otherwise
        # restore an already-ended sibling as the active span.
        if _current_span.get() is self:
            _current_span.set(self._parent_span)

        # Deliver to the backend if a sender is wired in.
        if self._tracer is not None and self._tracer._sender is not None:
            self._tracer._sender.enqueue(self)
    
    def to_dict(self):
        return {
            "span_id": str(self.span_id),
            "trace_id": str(self.trace_id),
            "parent_span_id": str(self.parent_span_id) if self.parent_span_id else None,
            "root_span_id": str(self.root_span_id or self.span_id),
            "name": self.name,
            "span_type": self.span_type.value,
            "model": self.model,
            "started_at": self.started_at.isoformat(),
            "ended_at": self.ended_at.isoformat() if self.ended_at else None,
            "duration_ms": self.duration_ms,
            "input_data": self.input_data,
            # This is the public ingestion contract's field name.
            "output": self.output_data,
            "reasoning": self.reasoning,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "token_count": self.token_count,
            "cost_usd": self.cost_usd,
            "tool_calls": self.tool_calls,
            "stop_reason": self.stop_reason,
            "metadata": self.metadata,
            "post_end_logs": self.post_end_logs,
            "error": {
                "message": self.error.message,
                "type": self.error.type,
                "traceback": self.error.traceback,
            } if self.error else None,
        }

    def export(self):
        """Backward-compatible alias for the wire representation."""
        return self.to_dict()
    
    @property
    def permalink(self):
        # update yourdomain to actual address after creating web app
        return f"http://yourdomain.com/dashboard/traces/{self.trace_id}?span={self.span_id}"
    
class Tracer:
    def __init__(self):
        self._spans = {}
        self._sender = None
    
    def set_sender(self, sender) -> None:
        """Inject the AsyncEventSender so Span.end() can enqueue spans."""
        self._sender = sender

    def start_root_span(self, name, span_type, input_data=None, metadata=None, model=None):
        """Start a new trace root with a configurable span type."""
        span_id = uuid.uuid4()
        trace_id = uuid.uuid4()
        span = Span(
            span_id=span_id,
            trace_id=trace_id,
            parent_span_id=None,
            root_span_id=span_id,
            name=name,
            span_type=span_type,
            model=model,
            started_at=datetime.now(timezone.utc),
            input_data=input_data,
            metadata=metadata or {},
            _tracer=self,
            _parent_span=None,
        )
        self._spans[span_id] = span
        span._token = _current_span.set(span)
        return span

    def start_span(self, name, span_type, input_data=None, parent=None, metadata=None, model=None):
        parent_span = parent if parent is not None else _current_span.get()
        span_id = uuid.uuid4()
        trace_id = parent_span.trace_id if parent_span else uuid.uuid4()
        parent_span_id = parent_span.span_id if parent_span else None
        root_span_id = (parent_span.root_span_id or parent_span.span_id) if parent_span else span_id
        inherited_metadata = {}
        if parent_span is not None:
            inherited_metadata = {
                key: value
                for key, value in (parent_span.metadata or {}).items()
                if key in {
                    "workflow_name",
                    "project_id",
                    "agent_id",
                    "agent_name",
                    "agent_role",
                    "turn_id",
                    "parent_agent_id",
                }
            }
        inherited_metadata.update(metadata or {})
        span = Span(
            span_id = span_id,
            trace_id = trace_id,
            parent_span_id = parent_span_id,
            root_span_id = root_span_id,
            name = name,
            span_type = span_type, 
            model = model,
            started_at = datetime.now(timezone.utc),
            input_data = input_data,
            metadata = inherited_metadata,
            _tracer = self,
            _parent_span = parent_span,
            )
        self._spans[span_id] = span
        span._token = _current_span.set(span)
        return span

    def start_trace(self, name):
        return self.start_root_span(name, SpanType.TASK)
    
    def current_span(self):
        return _current_span.get()

    @contextmanager
    def use_span(self, span):
        """Make ``span`` the parent for work executed in this context.

        Context variables flow through normal async tasks.  Callers starting a
        new thread should enter this context inside that thread; process/queue
        boundaries should pass a serialised trace context and reconstruct it.
        """
        token = _current_span.set(span)
        try:
            yield span
        finally:
            _current_span.reset(token)

    def get_span(self, span_id):
        return self._spans.get(span_id)

    def log_to_span(self, span_id, post_end=False, **kwargs):
        span = self.get_span(span_id)
        if span is None:
            return None
        if post_end:
            span.post_end_log(**kwargs)
        else:
            span.log(**kwargs)
        return span

tracer = Tracer()

@dataclass
class AgentNode:
    agent_id: str
    agent_name: str
    role: str
    span_id: str
    model: str
    parent_agent_id: Optional[str] = None
    state: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
