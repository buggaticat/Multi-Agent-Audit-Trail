"""Batch request handlers for backend SDK instrumentation."""

from __future__ import annotations

from typing import Any, Awaitable, Callable

from ..tracer import Span, SpanError, SpanType, Tracer


def _start_llm_span(
    tracer_instance: Tracer,
    name: str,
    provider: str,
    model: str | None,
    input_data: dict[str, Any],
) -> Span:
    return tracer_instance.start_span(
        name=name,
        span_type=SpanType.LLM,
        model=model,
        input_data=input_data,
        metadata={"provider": provider, "api": name},
    )


async def intercept_tool_call(
    tracer: Tracer,
    call: dict[str, Any],
    operation: Callable[[], Awaitable[Any]],
    *,
    name_prefix: str = "tool",
) -> Any:
    """Run an async tool operation inside a standard AuditAgent tool span."""
    span = tracer.start_span(
        name=f"{name_prefix}.{call.get('name') or 'unknown'}",
        span_type=SpanType.TOOL,
        input_data=call.get("args") or {},
        metadata={"tool_call_id": call.get("id"), "tool_name": call.get("name")},
    )
    try:
        result = await operation()
        span.log(output_data={"result_type": type(result).__name__}, stop_reason="completed")
        return result
    except Exception as exc:
        span.log(error=SpanError(str(exc), type(exc).__name__), stop_reason="error")
        raise
    finally:
        span.end()


from .anthropic_batch import _anthropic_non_streaming
from .openai_batch import _openai_non_streaming

__all__ = [
    "intercept_tool_call",
    "_openai_non_streaming",
    "_anthropic_non_streaming",
]
