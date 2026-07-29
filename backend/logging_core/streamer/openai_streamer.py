"""
OpenAI Responses API — streaming interceptor.

Hooks into the server-sent event (SSE) stream produced by
client.responses.create(stream=True) and builds a span tree in real time:

  response.created
      → start LLM span

  response.output_item.added  (item.type in _TOOL_CALL_TYPES | _TOOL_OUTPUT_TYPES)
      → start TOOL span, store in _open_spans[item.id]

  response.output_item.added  (item.type == "message")
      → start MESSAGE span (FUNCTION type), store in _open_spans[item.id]

  response.output_item.added  (item.type == "reasoning")
      → accumulate reasoning text, no separate span

  response.output_item.added  (item.type == "compaction")
      → log metadata on LLM span, no separate span

  response.output_item.done
      → parse the completed item, log output on the open span, close it,
        pop from _open_spans

  response.completed
      → log usage / cost on the LLM span, close it

  response.failed | response.incomplete
      → log error / stop_reason on the LLM span, close it

Streaming events reference:
  https://developers.openai.com/api/reference/resources/responses/streaming-events

Token counts:
  Per the API docs, per-item token counts are NOT available in the streaming
  response.  Only the top-level response.usage object (emitted in
  response.completed) contains input_tokens and output_tokens for the whole
  call.  We record those on the LLM span only.

Content delta events (response.output_text.delta, response.reasoning_summary_text.delta,
response.content_part.added/.done, etc.) carry incremental text.  We accumulate
the final text from the *.done events rather than replaying every delta, since
the done events contain the complete accumulated content.
"""

from typing import Any, Callable, Dict, Iterator, Optional

from ..tracer import Span, SpanError, SpanType, Tracer, tracer as _default_tracer
from ..utils import _to_dict

from .openai_helper import (
        _TOOL_CALL_TYPES,
        _TOOL_OUTPUT_TYPES,
        _open_ai_estimate_cost,
        _extract_stop_reason,
        _parse_usage,
    )

# ─── Streaming state machine ─────────────────────────────────────────────────

class _StreamingState:
    """
    Mutable state held for the lifetime of one streaming response.

    Lifecycle:
      on_created()        → called once when response.created fires
      on_item_added()     → called for each response.output_item.added event
      on_item_done()      → called for each response.output_item.done event
      on_completed()      → called when response.completed fires
      on_failed()         → called when response.failed fires
      on_incomplete()     → called when response.incomplete fires
    """

    def __init__(
        self,
        llm_span:        Span,
        tracer:          Tracer,
        request_model:   Optional[str],
        cost_calculator: Callable,
    ):
        self.llm_span        = llm_span
        self.tracer          = tracer
        self.request_model   = request_model
        self.cost_calculator = cost_calculator

        # item_id → open Span (for tool and message items)
        self._open_spans: Dict[str, Span] = {}

        # After parsing the tool_call, append the span here for the output to be parsed
        self._tools_to_be_parsed: Dict[str, Span] = {}

        self.message = None
        self.reasoning = None

        # response_id set on response.created
        self._response_id: Optional[str] = None

        # Final model string (may differ from request_model if the server
        # returns an aliased model name in the response.created event)
        self._model: Optional[str] = request_model

    # ── Streaming event handlers ──────────────────────────────────────────────

    def on_created(self, event_map: Dict[str, Any]) -> None:
        """
        response.created
        Fields: type="response.created", response={id, model, status, ...}

        We receive the full response skeleton (status="in_progress") here.
        Use it to pin the model name and response_id on the LLM span.
        """
        response = _to_dict(event_map.get("response") or {})
        self._response_id = response.get("id")
        self._model       = response.get("model") or self.request_model

        self.llm_span.log(
            model    = self._model,
            metadata = {
                "response_id":          self._response_id,
                "previous_response_id": response.get("previous_response_id"),
                "status":               "in_progress",
            },
        )

    def on_item_added(self, event_map: Dict[str, Any]) -> None:
        """
        response.output_item.added
        Fields: type="response.output_item.added", output_index, item={id, type, status, ...}

        Fired when the model starts generating a new output item.
        We open a span here so the span's start time reflects when the item
        actually started streaming, giving an accurate duration.

        Classification:
          _TOOL_CALL_TYPES  → SpanType.TOOL span
          _TOOL_OUTPUT_TYPES → SpanType.TOOL span (output side)
          "message"         → SpanType.FUNCTION span (assistant message)
          "reasoning"       → no span, accumulate text later
          "compaction"      → no span, log metadata on LLM span later
          anything else     → no span (forward compatibility)
        """
        item     = _to_dict(event_map.get("item") or {})
        item_id  = item.get("id")
        item_type = item.get("type", "unknown")

        if not item_id:
            return

        set_tool_output_types = {item[:-7] for item in _TOOL_OUTPUT_TYPES}
        intersection = set.intersection(_TOOL_CALL_TYPES, set_tool_output_types)

        if item_type in intersection and item_type in _TOOL_CALL_TYPES:
            span = self.tracer.start_span(
                name      = item.get("name") or item_type,
                span_type = SpanType.TOOL,
                parent    = self.llm_span,
                input_data = {"item_id": item_id, "item_type": item_type},
                metadata  = {
                    "item_id":   item_id,
                    "item_type": item_type,
                    "call_id":   item.get("call_id"),
                },
            )
            self._open_spans[item_id] = span
        
        elif item_type in _TOOL_CALL_TYPES:
            span = self.tracer.start_span(
                name      = item.get("name") or item_type,
                span_type = SpanType.TOOL,
                parent    = self.llm_span,
                output_data = {"item_id": item_id, "item_type": item_type},
                metadata  = {
                    "item_id":   item_id,
                    "item_type": item_type,
                    "call_id":   item.get("call_id"),
                },
            )
            self._open_spans[item_id] = span

        elif item_type == "message":
            span = self.tracer.start_span(
                name      = "message",
                span_type = SpanType.LLM,
                parent    = self.llm_span,
                metadata  = {
                    "item_id":   item_id,
                    "item_type": item_type,
                },
            )
            self._open_spans[item_id] = span

        elif item_type == "reasoning":
            span = self.tracer.start_span(
                name      = "reasoning",
                span_type = SpanType.REASONING,
                parent    = self.llm_span,
                metadata  = {
                    "item_id":   item_id,
                    "item_type": item_type,
                },
            )
            self._open_spans[item_id] = span
        
        elif item_type == "compaction":
            span = self.tracer.start_span(
                name      = "compaction",
                span_type = SpanType.COMPACTION,
                parent    = self.llm_span,
                metadata  = {
                    "item_id":   item_id,
                    "item_type": item_type,
                },
            )
            self._open_spans[item_id] = span

    def on_item_done(self, event_map: Dict[str, Any]) -> None:
        """
        response.output_item.done
        Fields: type="response.output_item.done", output_index, item={id, type, status, ...}

        Fired when the model finishes generating an output item.  The item
        object here is COMPLETE — all fields are populated.  We parse it,
        log output on the open span, and close the span.

        For reasoning and compaction (no open span), we accumulate text or
        log metadata on the LLM span.
        """
        item      = _to_dict(event_map.get("item") or {})
        item_id   = item.get("id")
        item_type = item.get("type", "unknown")
        span = self._open_spans.pop(item_id, None)
        set_tool_output_types = {item[:-7] for item in _TOOL_OUTPUT_TYPES}
        intersection = set.intersection(_TOOL_CALL_TYPES, set_tool_output_types)

        if item_type in _TOOL_OUTPUT_TYPES:
            call_id = item.get("call_id")
            stored_span = self._tools_to_be_parsed.pop(call_id, None)
            if stored_span is not None:
                stored_span.log(
                    output_data={"item": item},
                    stop_reason=item.get("status") or "completed",
                )
                stored_span.end()
            return

        # Ignore forward-compatible output items for which no span was opened.
        if span is None:
            return

        if item_type in intersection and item_type in _TOOL_CALL_TYPES:
            call_id = item.get("call_id")
            span.log(
                input_data      = {"item": item},
                stop_reason = item.get("status") or item.get("status") or "completed",
            )
            self._tools_to_be_parsed[call_id] = span
            return
        elif item_type in _TOOL_CALL_TYPES:
            span.log(
                output_data      = {"item": item},
                stop_reason = item.get("status") or item.get("status") or "completed",
            )
        elif item_type == "message":
            text_parts = []
            for block in item.get("content") or []:
                if block.get("type") == "output_text":
                    t = block.get("text")
                    if t:
                        text_parts.append(t)
            output_text = "\n".join(text_parts).strip() or None
            output_data = {"content": item.get("content"), "output_text": output_text}
            self.message = output_data
            span.log(
                output_data = {"content": item.get("content"), "output_text": output_text},
                stop_reason = item.get("status"),
            )
        elif item_type == "reasoning":
            reasoning_parts = []
            for block in item.get("summary") or []:
                if block.get("type") == "summary_text":
                    t = block.get("text")
                    if t:
                        reasoning_parts.append(t)
            output_text = "\n".join(reasoning_parts).strip() or None
            output_data = {"summary": item.get("summary"), "output_text": output_text}
            self.reasoning = output_data
            span.log(
                output_data = output_data,
                stop_reason = item.get("status"),
            )
        elif item_type == "compaction":
            if span is not None:
                span.log(
                    output_data = {"item": item},
                    stop_reason = item.get("status") or "completed",
                )
        span.end()

    def on_completed(self, event_map: Dict[str, Any]) -> None:
        """
        response.completed
        Fields: type="response.completed", response={id, model, status, usage, ...}

        The response is fully done.  The response object here contains the
        definitive usage counts for the whole call.  We log these on the LLM
        span and close it.
        """
        response    = _to_dict(event_map.get("response") or {})
        stop_reason = _extract_stop_reason(response)

        input_t, output_t, total_t = _parse_usage(response.get("usage"))
        model    = response.get("model") or self._model
        cost_usd = self.cost_calculator(model, input_t, output_t)

        self.llm_span.log(
            model         = model,
            output        = {
                "response_id": self._response_id,
                "status":      "completed",
                "output_text": self.message,
            },
            reasoning     = self.reasoning,
            input_tokens  = input_t,
            output_tokens = output_t,
            token_count   = total_t,
            cost_usd      = cost_usd,
            stop_reason   = stop_reason,
            metadata      = {
                "response_id": self._response_id,
                "status":      "completed",
            },
        )
        self._close_all_open_spans(stop_reason="completed")
        self.llm_span.end()

    def on_failed(self, event_map: Dict[str, Any]) -> None:
        """
        response.failed
        Fields: type="response.failed", response={id, status, error={code,message}}

        The model failed to produce a response.
        """
        response = _to_dict(event_map.get("response") or {})
        error    = _to_dict(response.get("error") or {})
        self.llm_span.log(
            error       = SpanError(
                message = error.get("message", "unknown error"),
                type    = error.get("code", "response_failed"),
            ),
            stop_reason = "failed",
            metadata    = {
                "response_id": self._response_id,
                "status":      "failed",
                "error_code":  error.get("code"),
            },
        )
        self._close_all_open_spans(stop_reason="failed")
        self.llm_span.end()

    def on_incomplete(self, event_map: Dict[str, Any]) -> None:
        """
        response.incomplete
        Fields: type="response.incomplete",
                response={id, status, incomplete_details={reason}, usage}

        The response was cut short (max_output_tokens or content_filter).
        Usage is still available so we record it.
        """
        response    = _to_dict(event_map.get("response") or {})
        stop_reason = _extract_stop_reason(response)

        input_t, output_t, total_t = _parse_usage(response.get("usage"))
        model    = response.get("model") or self._model
        cost_usd = self.cost_calculator(model, input_t, output_t)

        details = _to_dict(response.get("incomplete_details") or {})

        self.llm_span.log(
            model         = model,
            output        = {
                "response_id": self._response_id,
                "status":      "incomplete",
                "output_text": self.message,
            },
            reasoning     = self.reasoning,
            input_tokens  = input_t,
            output_tokens = output_t,
            token_count   = total_t,
            cost_usd      = cost_usd,
            stop_reason   = stop_reason,
            metadata      = {
                "response_id":      self._response_id,
                "status":           "incomplete",
                "incomplete_reason": details.get("reason"),
            },
        )
        self._close_all_open_spans(stop_reason=stop_reason or "incomplete")
        self.llm_span.end()

    # ── Internal helpers ──────────────────────────────────────────────────────

    def _close_all_open_spans(self, stop_reason: str) -> None:
        """
        Close any spans that are still open when the stream ends.

        This handles edge cases where the stream terminates (failed/incomplete)
        before all item.done events are emitted.  Without this, those spans
        would never be ended and their data would never be sent.
        """
        for item_id, span in list(self._open_spans.items()):
            span.log(stop_reason=stop_reason)
            span.end()
        self._open_spans.clear()
        for _, span in list(self._tools_to_be_parsed.items()):
            span.log(stop_reason=stop_reason)
            span.end()
        self._tools_to_be_parsed.clear()


# ─── Event router ─────────────────────────────────────────────────────────────

# Maps event type strings to _StreamingState handler method names.
# Only the events that affect span management are listed here.
# Delta events (*.delta, content_part.added, etc.) are intentionally excluded
# because we capture final content from the *.done events instead.
_EVENT_HANDLERS: Dict[str, str] = {
    "response.created":            "on_created",
    "response.output_item.added":  "on_item_added",
    "response.output_item.done":   "on_item_done",
    "response.completed":          "on_completed",
    "response.failed":             "on_failed",
    "response.incomplete":         "on_incomplete",
}


# ─── Public interceptor class ─────────────────────────────────────────────────

class OpenAIStreamingInterceptor:
    """
    Wraps client.responses.create(stream=True) and instruments the event stream.

    Usage:
        from openai import OpenAI
        from auditagent.openai_streaming_interceptor import OpenAIStreamingInterceptor

        client      = OpenAI()
        interceptor = OpenAIStreamingInterceptor(client)

        # Iterate exactly like the native stream:
        for event in interceptor.create(model="gpt-4o", input="Hello!", stream=True):
            if event.type == "response.output_text.delta":
                print(event.delta, end="", flush=True)
    """

    def __init__(
        self,
        client:          Any,
        tracer_instance: Optional[Tracer] = None,
        cost_calculator: Optional[Callable[[str, Optional[int], Optional[int]], Optional[float]]] = None,
        parent_span:     Optional[Span] = None,
        create_fn:       Optional[Callable[..., Any]] = None,
    ):
        self.client          = client
        self.tracer          = tracer_instance or _default_tracer
        self.cost_calculator = cost_calculator or _open_ai_estimate_cost
        self.parent_span     = parent_span
        # ``wrap()`` passes the original SDK method here to avoid recursion
        # after client.responses.create has been monkey-patched.
        self.create_fn       = create_fn or client.responses.create

    def create(self, **kwargs: Any) -> Iterator[Any]:
        """
        Drop-in replacement for client.responses.create(stream=True, **kwargs).

        Yields every raw SSE event object unchanged so the caller's event loop
        is unaffected.  Span management happens as a side effect of iteration.

        If stream=False is passed, raises ValueError — use OpenAIResponseInterceptor
        for non-streaming calls.
        """
        if not kwargs.get("stream", True):
            raise ValueError(
                "OpenAIStreamingInterceptor is for streaming calls only. "
                "Pass stream=True or use OpenAIResponseInterceptor for non-streaming."
            )

        # Ensure stream=True is in kwargs when forwarded to the SDK.
        kwargs = {**kwargs, "stream": True}
        request_model = kwargs.get("model")

        # ── 1. Start the LLM span before the HTTP request ─────────────────────
        llm_span = self.tracer.start_span(
            name       = "openai.responses.create.stream",
            span_type  = SpanType.LLM,
            model      = request_model,
            parent     = self.parent_span,
            input_data = {
                "model":                request_model,
                "input":                kwargs.get("input"),
                "instructions":         kwargs.get("instructions"),
                "tools":                kwargs.get("tools"),
                "previous_response_id": kwargs.get("previous_response_id"),
                "temperature":          kwargs.get("temperature"),
                "max_output_tokens":    kwargs.get("max_output_tokens"),
                "store":                kwargs.get("store"),
                "reasoning":            kwargs.get("reasoning"),
                "parallel_tool_calls":  kwargs.get("parallel_tool_calls"),
            },
            metadata = {
                "provider": "openai",
                "api":      "responses.stream",
            },
        )

        # ── 2. Create the streaming state machine ─────────────────────────────
        state = _StreamingState(
            llm_span        = llm_span,
            tracer          = self.tracer,
            request_model   = request_model,
            cost_calculator = self.cost_calculator,
        )

        # ── 3. Open the stream ────────────────────────────────────────────────
        try:
            stream = self.create_fn(**kwargs)
        except Exception as exc:
            llm_span.log(
                error       = SpanError(message=str(exc), type=type(exc).__name__),
                stop_reason = "error",
            )
            llm_span.end()
            raise

        # ── 4. Iterate and route events ───────────────────────────────────────
        try:
            for event in stream:
                # Route to the appropriate handler if we know this event type.
                event_map   = _to_dict(event)
                event_type  = event_map.get("type") or getattr(event, "type", None)
                handler_name = _EVENT_HANDLERS.get(event_type)
                if handler_name:
                    handler = getattr(state, handler_name)
                    try:
                        handler(event_map)
                    except Exception as handler_exc:
                        # Handler errors must never propagate to the caller.
                        # Log on the LLM span and continue yielding events.
                        llm_span.log(
                            metadata={"handler_error": str(handler_exc), "event_type": event_type}
                        )

                # Always yield the raw event unchanged.
                yield event

        except Exception as stream_exc:
            # Stream iteration failed (network error, timeout, etc.)
            # Close any open spans and log the error.
            llm_span.log(
                error       = SpanError(message=str(stream_exc), type=type(stream_exc).__name__),
                stop_reason = "error",
            )
            state._close_all_open_spans(stop_reason="error")
            # Only end the LLM span if it wasn't already ended by a terminal event.
            if llm_span.ended_at is None:
                llm_span.end()
            raise
