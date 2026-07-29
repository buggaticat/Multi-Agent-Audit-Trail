"""
Anthropic Messages API — streaming interceptor.

Hooks into the server-sent event (SSE) stream produced by
client.messages.stream(...) and builds a span tree in real time.

Event flow (per the Anthropic streaming docs):

  message_start
      → start LLM span, capture message_id and initial usage

  content_block_start  (block.type in _NON_TOOL_CONTENT_BLOCK_TYPES)
      → start a SpanType.LLM child span for text / SpanType.REASONING for thinking

  content_block_start  (block.type not in _NON_TOOL_CONTENT_BLOCK_TYPES)
      → start a SpanType.TOOL span, store in _open_block_spans[index]

  content_block_delta  — accumulated per block index into _block_accumulators:
      text_delta          → append to text accumulator for that block
      thinking_delta      → append to thinking accumulator for that block
      signature_delta     → store signature for that block
      input_json_delta    → append partial JSON for tool blocks
      citations_delta     → append citation objects for text blocks

  content_block_stop
      → finalize the block: log accumulated content onto its span, end span

  message_delta
      → capture stop_reason and cumulative output token count (no span action)

  message_stop
      → call stream.get_final_message() to get definitive usage,
        log on LLM span, close it

  error event
      → log SpanError on LLM span, close all open spans, close LLM span

Delta types (content_block_delta.delta.type):
  text_delta          text block        → delta.text
  thinking_delta      thinking block    → delta.thinking
  signature_delta     thinking block    → delta.signature  (integrity token)
  input_json_delta    tool_use block    → delta.partial_json
  citations_delta     text block        → delta.citation   (Citation object/dict)

Content block types that are NOT tools (_NON_TOOL_CONTENT_BLOCK_TYPES):
  text, thinking, redacted_thinking, container_upload

Everything else (tool_use, server_tool_use, web_search_tool_result,
code_execution_tool_result, ...) is treated as a TOOL span.

Token counts:
  input_tokens are known from message_start.
  output_tokens are cumulative in message_delta and final in get_final_message().
  We record the definitive values from get_final_message() on the LLM span.

Reference:
  https://docs.anthropic.com/en/api/messages-streaming
  https://docs.anthropic.com/en/build-with-claude/extended-thinking#streaming-thinking
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterator, List, Optional


from ..tracer import Span, SpanError, SpanType, Tracer, tracer as _default_tracer
from ..utils import _to_dict, _parse_json_if_string
from .anthropic_helper import (
        _anthropic_estimate_cost,
        _is_tool_content_block,
        _parse_usage,
        _stream_event_type,
    )

# ── Per-block accumulator ──────────────────────────────────────────────────────

@dataclass
class _BlockAccumulator:
    """
    Accumulates incremental deltas for one content block.

    For non-tool blocks (text, thinking, redacted_thinking, container_upload):
      - text_parts:      accumulated text_delta chunks
      - thinking_parts:  accumulated thinking_delta chunks (thinking blocks)
      - signature:       final signature_delta value (thinking blocks)
      - citations:       list of citation dicts from citations_delta (text blocks)

    For tool blocks (tool_use, server_tool_use, ...):
      - json_parts:      accumulated input_json_delta chunks → parsed on stop
    """

    block_type:     str
    block_index:    int
    block_id:       Optional[str]   = None   # tool_use id, if present
    block_name:     Optional[str]   = None   # tool name, if present

    # Non-tool deltas
    text_parts:     List[str]       = field(default_factory=list)
    thinking_parts: List[str]       = field(default_factory=list)
    signature:      Optional[str]   = None
    citations:      List[Any]       = field(default_factory=list)

    # Tool deltas
    json_parts:     List[str]       = field(default_factory=list)

    def apply_delta(self, delta_map: Dict[str, Any]) -> None:
        """Dispatch a delta dict to the right accumulator field."""
        delta_type = delta_map.get("type", "")

        if delta_type == "text_delta":
            text = delta_map.get("text")
            if text:
                self.text_parts.append(text)

        elif delta_type == "thinking_delta":
            thinking = delta_map.get("thinking")
            if thinking:
                self.thinking_parts.append(thinking)

        elif delta_type == "signature_delta":
            # One signature per thinking block; overwrite is safe.
            self.signature = delta_map.get("signature")

        elif delta_type == "input_json_delta":
            # Partial JSON string for tool inputs; concatenate and parse on stop.
            partial = delta_map.get("partial_json")
            if partial:
                self.json_parts.append(partial)

        elif delta_type == "citations_delta":
            # citations_delta carries a single citation object alongside text.
            citation = delta_map.get("citation")
            if citation is not None:
                self.citations.append(_to_dict(citation) if not isinstance(citation, dict) else citation)

    def accumulated_text(self) -> Optional[str]:
        return "".join(self.text_parts) or None

    def accumulated_thinking(self) -> Optional[str]:
        return "".join(self.thinking_parts) or None

    def accumulated_json(self) -> Optional[Any]:
        """Parse the accumulated partial-JSON string into a Python object."""
        raw = "".join(self.json_parts)
        return _parse_json_if_string(raw) or raw


# ── Streaming state machine ────────────────────────────────────────────────────

class _StreamingState:
    """
    Mutable state for the lifetime of one Anthropic streaming response.

    Lifecycle:
      on_message_start()       → called once when message_start fires
      on_content_block_start() → called for each content_block_start event
      on_content_block_delta() → called for each content_block_delta event
      on_content_block_stop()  → called for each content_block_stop event
      on_message_delta()       → called for each message_delta event
      on_message_stop()        → called once when message_stop fires;
                                 uses stream.get_final_message() for definitive data
      on_error()               → called on a SSE error event
    """

    def __init__(
        self,
        llm_span:        Span,
        tracer:          Tracer,
        request_model:   Optional[str],
        cost_calculator: Callable,
    ) -> None:
        self.llm_span        = llm_span
        self.tracer          = tracer
        self.request_model   = request_model
        self.cost_calculator = cost_calculator

        # block index → open Span
        self._open_block_spans:    Dict[int, Span]              = {}
        # block index → accumulator
        self._block_accumulators:  Dict[int, _BlockAccumulator] = {}

        # Top-level message metadata pinned on message_start
        self._message_id:    Optional[str] = None
        self._model:         Optional[str] = request_model

        # Interim values from message_delta; superseded by get_final_message().
        self._stop_reason:   Optional[str] = None
        self._stop_details:  Optional[str] = None
        self._input_tokens:  Optional[int] = None
        self._output_tokens: Optional[int] = None

    # ── Event handlers ────────────────────────────────────────────────────────

    def on_message_start(self, event_map: Dict[str, Any]) -> None:
        """
        message_start
        Fields: type="message_start",
                message={id, type, role, model, content:[], stop_reason:null,
                         stop_sequence:null, usage:{input_tokens, output_tokens}}

        Pin message_id, model, and initial input token count on the LLM span.
        """
        message = _to_dict(event_map.get("message") or {})
        self._message_id = message.get("id")
        self._model      = message.get("model") or self.request_model

        self.llm_span.log(
            model    = self._model,
            metadata = {
                "message_id": self._message_id,
                "role":       message.get("role"),
                "status":     "in_progress",
            },
        )

    def on_content_block_start(self, event_map: Dict[str, Any]) -> None:
        """
        content_block_start
        Fields: type="content_block_start", index=N,
                content_block={type, [id], [name], text:"", thinking:"", signature:"", input:{}}

        Open a child span and create an accumulator for this block.

        Non-tool blocks:
          text                → SpanType.LLM child span
          thinking            → SpanType.REASONING child span
          redacted_thinking   → SpanType.REASONING child span (no deltas, just signature)
          container_upload    → SpanType.LLM child span (metadata only)

        Tool blocks (everything else):
          tool_use / server_tool_use / *_tool_result / ... → SpanType.TOOL child span
        """
        index      = event_map.get("index", 0)
        raw_block  = event_map.get("content_block") or {}
        block_map  = _to_dict(raw_block)
        block_type = block_map.get("type")
        block_id   = block_map.get("id")

        acc = _BlockAccumulator(
            block_type  = block_type,
            block_index = index,
            block_id    = block_id,
        )
        self._block_accumulators[index] = acc

        if _is_tool_content_block(block_type):
            span = self.tracer.start_span(
                name       = block_type,
                span_type  = SpanType.TOOL,
                parent     = self.llm_span,
                input_data = {
                    "block_index": index,
                    "block_type":  block_type,
                    "block_id":    block_id,
                },
                metadata   = {
                    "block_index": index,
                    "block_type":  block_type,
                    "block_id":    block_id,
                },
            )

        elif block_type in ("thinking", "redacted_thinking"):
            span = self.tracer.start_span(
                name       = block_type,
                span_type  = SpanType.REASONING,
                parent     = self.llm_span,
                input_data = {
                    "block_index": index,
                    "block_type":  block_type,
                },
                metadata   = {
                    "block_index": index,
                    "block_type":  block_type,
                },
            )

        else:
            # text and any forward-compatible non-tool types.
            span = self.tracer.start_span(
                name       = block_type,
                span_type  = SpanType.LLM,
                parent     = self.llm_span,
                input_data = {
                    "block_index": index,
                    "block_type":  block_type,
                },
                metadata   = {
                    "block_index": index,
                    "block_type":  block_type,
                },
            )

        self._open_block_spans[index] = span

    def on_content_block_delta(self, event_map: Dict[str, Any]) -> None:
        """
        content_block_delta
        Fields: type="content_block_delta", index=N,
                delta={type, <type-specific fields>}

        Route to the accumulator for this block index.

        Delta types handled by _BlockAccumulator.apply_delta():
          text_delta        → delta.text          (text blocks)
          thinking_delta    → delta.thinking      (thinking blocks)
          signature_delta   → delta.signature     (thinking blocks, arrives pre-stop)
          input_json_delta  → delta.partial_json  (tool_use / server_tool_use blocks)
          citations_delta   → delta.citation      (text blocks with citations feature)
        """
        index     = event_map.get("index", 0)
        raw_delta = event_map.get("delta") or {}
        delta_map = _to_dict(raw_delta)

        acc = self._block_accumulators.get(index)
        if acc is not None:
            acc.apply_delta(delta_map)

    def on_content_block_stop(self, event_map: Dict[str, Any]) -> None:
        """
        content_block_stop
        Fields: type="content_block_stop", index=N

        Finalize the accumulator for this block, log complete output on the
        span, and end the span.

        Tool blocks:       log reconstructed input JSON as output_data.
        Thinking blocks:   log accumulated thinking text + signature.
        Text / other:      log accumulated text (+ citations if present).
        """
        index = event_map.get("index", 0)
        span  = self._open_block_spans.pop(index, None)
        acc   = self._block_accumulators.pop(index, None)

        if span is None or acc is None:
            return

        block_type = acc.block_type

        if _is_tool_content_block(block_type) or block_type == "redacted_thinking":
            parsed_input = acc.accumulated_json()
            span.log(
                output_data = {
                    "block_type": block_type,
                    "block_id":   acc.block_id,
                    "input":      parsed_input,
                },
                stop_reason = "completed",
            )

        elif block_type == "thinking":
            thinking_text = acc.accumulated_thinking()
            span.log(
                output_data = {
                    "block_type": block_type,
                    "thinking":   thinking_text,
                    "signature":  acc.signature,
                },
                stop_reason = "completed",
            )
        else:
            # text, container_upload, etc.
            text = acc.accumulated_text()
            output: Dict[str, Any] = {
                "block_type": block_type,
                "text":       text,
            }
            if acc.citations:
                output["citations"] = acc.citations
            span.log(
                output_data = output,
                stop_reason = "completed",
            )

        span.end()

    def on_message_delta(self, event_map: Dict[str, Any]) -> None:
        """
        message_delta
        Fields: type="message_delta",
                delta={stop_reason, stop_sequence},

        Capture stop_reason and running output token count for fallback.
        These are superseded by the definitive values from get_final_message().
        We do NOT perform any span action here.
        """
        delta_map = _to_dict(event_map.get("delta") or {})
        self._stop_reason = delta_map.get("stop_reason") or self._stop_reason
        self._stop_details = delta_map.get("stop_details") or self._stop_details

    def on_message_stop(self, final_message: Any) -> None:
        """
        Called after the message_stop SSE event, with the accumulated final
        Message object from stream.get_final_message().

        Logs definitive usage, cost, and stop_reason on the LLM span, then
        closes it.  Any still-open block spans are closed first (edge case).
        """
        msg_map = _to_dict(final_message)

        input_t, output_t, total_t = _parse_usage(msg_map.get("usage"))
        # Fall back to interim values collected from message_delta if needed.

        model       = msg_map.get("model") or self._model
        stop_reason = msg_map.get("stop_reason") or self._stop_reason
        cost_usd    = self.cost_calculator(model, input_t, output_t)

        # Build a compact output text from the final content blocks.
        text_parts = []
        for block in msg_map.get("content") or []:
            b = _to_dict(block)
            if b.get("type") == "text" and b.get("text"):
                text_parts.append(b["text"])
        output_text = "\n".join(text_parts).strip() or None

        self.llm_span.log(
            model         = model,
            output        = {
                "message_id":  self._message_id,
                "stop_reason": stop_reason,
                "output_text": output_text,
            },
            input_tokens  = input_t,
            output_tokens = output_t,
            token_count   = total_t,
            cost_usd      = cost_usd,
            stop_reason   = stop_reason,
            metadata      = {
                "message_id": self._message_id,
                "status":     "completed",
            },
        )
        self._close_all_open_spans(stop_reason="completed")
        self.llm_span.end()

    def on_error(self, event_map: Dict[str, Any]) -> None:
        """
        SSE error event.
        Fields: type="error", error={type, message}

        Log the error on the LLM span, close all open block spans, end LLM span.
        """
        error_map = _to_dict(event_map.get("error") or {})
        self.llm_span.log(
            error = SpanError(
                message = error_map.get("message", "unknown error"),
                type    = error_map.get("type", "stream_error"),
            ),
            stop_reason = "error",
            metadata    = {
                "message_id": self._message_id,
                "status":     "error",
                "error_type": error_map.get("type"),
            },
        )
        self._close_all_open_spans(stop_reason="error")
        self.llm_span.end()

    # ── Internal helpers ──────────────────────────────────────────────────────

    def _close_all_open_spans(self, stop_reason: str) -> None:
        """
        Close any block spans that are still open when the stream ends.
        Handles edge cases where termination occurs before content_block_stop
        events are received (e.g. network interruption, SSE error).
        """
        for _, span in list(self._open_block_spans.items()):
            span.log(stop_reason=stop_reason)
            span.end()
        self._open_block_spans.clear()
        self._block_accumulators.clear()


# ── Event router ───────────────────────────────────────────────────────────────

_EVENT_HANDLERS: Dict[str, str] = {
    "message_start":       "on_message_start",
    "content_block_start": "on_content_block_start",
    "content_block_delta": "on_content_block_delta",
    "content_block_stop":  "on_content_block_stop",
    "message_delta":       "on_message_delta",
    "error":               "on_error",
}

# ── Public interceptor class ───────────────────────────────────────────────────

class AnthropicStreamingInterceptor:
    """
    Wraps client.messages.stream(...) and instruments the SSE event stream.
    """
 
    def __init__(
        self,
        client:          Any,
        tracer_instance: Optional[Tracer]                                              = None,
        cost_calculator: Optional[Callable[[str, Optional[int], Optional[int]], Optional[float]]] = None,
        parent_span:     Optional[Span]                                                 = None,
        stream_fn:       Optional[Callable[..., Any]]                                   = None,
    ) -> None:
        self.client          = client
        self.tracer          = tracer_instance or _default_tracer
        self.cost_calculator = cost_calculator or _anthropic_estimate_cost
        self.parent_span     = parent_span
        # ``wrap()`` supplies the unpatched method so interception cannot
        # recurse through client.messages.stream.
        self.stream_fn       = stream_fn or client.messages.stream
 
    def create(self, **kwargs: Any) -> Iterator[Any]:
        """
        Drop-in replacement for client.messages.stream(**kwargs), expressed as
        a plain generator so callers can iterate directly — identical pattern
        to OpenAIStreamingInterceptor.create().
 
        Yields every raw SSE event object unchanged so the caller's loop is
        unaffected.  Span management happens as a side effect of iteration.
 
        The underlying SDK stream context manager (__enter__ / __exit__) is
        managed internally via contextlib.contextmanager; the caller never
        needs to use a `with` block.
        """
        request_model = kwargs.get("model")
 
        # ── 1. Start the LLM span before the HTTP request ──────────────────
        llm_span = self.tracer.start_span(
            name       = "anthropic.messages.stream",
            span_type  = SpanType.LLM,
            model      = request_model,
            parent     = self.parent_span,
            input_data = {
                "model":       request_model,
                "messages":    kwargs.get("messages"),
                "system":      kwargs.get("system"),
                "tools":       kwargs.get("tools"),
                "temperature": kwargs.get("temperature"),
                "max_tokens":  kwargs.get("max_tokens"),
                "thinking":    kwargs.get("thinking"),
                "tool_choice": kwargs.get("tool_choice"),
            },
            metadata = {
                "provider": "anthropic",
                "api":      "messages.stream",
            },
        )
 
        # ── 2. Create the streaming state machine ───────────────────────────
        state = _StreamingState(
            llm_span        = llm_span,
            tracer          = self.tracer,
            request_model   = request_model,
            cost_calculator = self.cost_calculator,
        )
 
        # ── 3. Open the SDK stream (manages __enter__ / __exit__) ───────────
        try:
            stream_ctx = self.stream_fn(**kwargs)
            stream = stream_ctx.__enter__()
        except Exception as exc:
            llm_span.log(
                error       = SpanError(message=str(exc), type=type(exc).__name__),
                stop_reason = "error",
            )
            llm_span.end()
            raise
 
        # ── 4. Iterate and route events ─────────────────────────────────────
        try:
            for event in stream:
                event_map  = _to_dict(event)
                event_type = _stream_event_type(event, event_map)
 
                handler_name = _EVENT_HANDLERS.get(event_type or "")
                if handler_name:
                    handler = getattr(state, handler_name)
                    try:
                        handler(event_map)
                    except Exception as handler_exc:
                        # Handler errors must never propagate to the caller.
                        # Log on the LLM span and continue yielding events.
                        llm_span.log(
                            metadata = {
                                "handler_error": str(handler_exc),
                                "event_type":    event_type,
                            }
                        )
 
                # Always yield the raw event unchanged.
                yield event
 
        except Exception as stream_exc:
            # Stream iteration failed — network error, timeout, etc.
            llm_span.log(
                error       = SpanError(message=str(stream_exc), type=type(stream_exc).__name__),
                stop_reason = "error",
            )
            state._close_all_open_spans(stop_reason="error")
            if llm_span.ended_at is None:
                llm_span.end()
            stream_ctx.__exit__(type(stream_exc), stream_exc, stream_exc.__traceback__)
            raise
 
        # ── 5. Stream finished cleanly — get definitive usage and close ─────
        try:
            final_message = stream.get_final_message()
            state.on_message_stop(final_message)
        except Exception as final_exc:
            llm_span.log(
                error       = SpanError(message=str(final_exc), type=type(final_exc).__name__),
                stop_reason = "error",
            )
            state._close_all_open_spans(stop_reason="error")
            if llm_span.ended_at is None:
                llm_span.end()
        finally:
            stream_ctx.__exit__(None, None, None)
 
