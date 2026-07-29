"""Non-streaming OpenAI request handler for backend SDK instrumentation."""

from __future__ import annotations

from typing import Any, Callable

from ..streamer.openai_helper import _TOOL_CALL_TYPES
from ..streamer.openai_streamer import _StreamingState as _OpenAIState
from ..tracer import SpanError, Tracer
from ..utils import _to_dict
from . import _start_llm_span


def _openai_non_streaming(
    create_fn: Callable[..., Any],
    tracer_instance: Tracer,
    cost_calculator: Callable[..., Any],
    kwargs: dict[str, Any],
) -> Any:
    model = kwargs.get("model")
    llm_span = _start_llm_span(
        tracer_instance,
        "openai.responses.create",
        "openai",
        model,
        {
            "model": model,
            "input": kwargs.get("input"),
            "instructions": kwargs.get("instructions"),
            "tools": kwargs.get("tools"),
            "previous_response_id": kwargs.get("previous_response_id"),
        },
    )
    state = _OpenAIState(llm_span, tracer_instance, model, cost_calculator)
    try:
        response = create_fn(**kwargs)
        response_map = _to_dict(response)
        state.on_created({"response": response_map})
        supported_items = _TOOL_CALL_TYPES | {"message", "reasoning", "compaction"}
        for raw_item in response_map.get("output") or []:
            item = _to_dict(raw_item)
            if item.get("type") not in supported_items:
                continue
            event = {"item": item}
            state.on_item_added(event)
            state.on_item_done(event)
        state.on_completed({"response": response_map})
        return response
    except Exception as exc:
        llm_span.log(
            error=SpanError(message=str(exc), type=type(exc).__name__),
            stop_reason="error",
        )
        state._close_all_open_spans(stop_reason="error")
        llm_span.end()
        raise

