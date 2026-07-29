"""Non-streaming Anthropic request handler for backend SDK instrumentation."""

from __future__ import annotations

from typing import Any, Callable

from ..tracer import SpanError, SpanType, Tracer
from ..utils import _to_dict
from . import _start_llm_span


def _anthropic_non_streaming(
    create_fn: Callable[..., Any],
    tracer_instance: Tracer,
    cost_calculator: Callable[..., Any],
    kwargs: dict[str, Any],
) -> Any:
    model = kwargs.get("model")
    llm_span = _start_llm_span(
        tracer_instance,
        "anthropic.messages.create",
        "anthropic",
        model,
        {
            "model": model,
            "messages": kwargs.get("messages"),
            "system": kwargs.get("system"),
            "tools": kwargs.get("tools"),
            "max_tokens": kwargs.get("max_tokens"),
        },
    )
    try:
        response = create_fn(**kwargs)
        response_map = _to_dict(response)
        usage = _to_dict(response_map.get("usage") or {})
        input_tokens = usage.get("input_tokens")
        output_tokens = usage.get("output_tokens")
        total_tokens = usage.get("total_tokens")
        if total_tokens is None and (input_tokens is not None or output_tokens is not None):
            total_tokens = (input_tokens or 0) + (output_tokens or 0)

        text_parts = []
        for index, raw_block in enumerate(response_map.get("content") or []):
            block = _to_dict(raw_block)
            block_type = block.get("type", "unknown")
            if block_type == "text":
                if block.get("text"):
                    text_parts.append(block["text"])
                span_type = SpanType.LLM
            elif block_type in {"thinking", "redacted_thinking"}:
                span_type = SpanType.REASONING
            else:
                span_type = SpanType.TOOL
            block_span = tracer_instance.start_span(
                name=block.get("name") or block_type,
                span_type=span_type,
                parent=llm_span,
                input_data={"block_index": index, "block_type": block_type},
                metadata={
                    "block_index": index,
                    "block_type": block_type,
                    "block_id": block.get("id"),
                },
            )
            block_span.log(output_data={"block": block}, stop_reason="completed")
            block_span.end()

        stop_reason = response_map.get("stop_reason") or "completed"
        llm_span.log(
            model=response_map.get("model") or model,
            output_data={
                "message_id": response_map.get("id"),
                "output_text": "\n".join(text_parts).strip() or None,
            },
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            token_count=total_tokens,
            cost_usd=cost_calculator(response_map.get("model") or model, input_tokens, output_tokens),
            stop_reason=stop_reason,
            metadata={"message_id": response_map.get("id"), "status": "completed"},
        )
        llm_span.end()
        return response
    except Exception as exc:
        llm_span.log(
            error=SpanError(message=str(exc), type=type(exc).__name__),
            stop_reason="error",
        )
        llm_span.end()
        raise

