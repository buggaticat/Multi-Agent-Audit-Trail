"""One-call instrumentation for supported synchronous AI clients."""

from __future__ import annotations

import functools
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Iterator, Optional

from anthropic import Anthropic
from openai import OpenAI

from .multi_agent_logging import MultiAgentLogger
from .streamer.anthropic_helper import _anthropic_estimate_cost
from .streamer.anthropic_streamer import AnthropicStreamingInterceptor
from .streamer.openai_helper import (
    _TOOL_CALL_TYPES,
    _open_ai_estimate_cost,
)
from .streamer.openai_streamer import OpenAIStreamingInterceptor, _StreamingState as _OpenAIState
from .tracer import Span, SpanError, SpanType, Tracer, tracer as _default_tracer
from .utils import _to_dict


@dataclass(frozen=True)
class AuditAgentClientContext:
    """Instrumentation handles attached to a wrapped client as ``auditagent``."""

    tracer: Tracer
    multi_agent: MultiAgentLogger
    provider: str


class _GeneratorStreamManager:
    """Minimal context-manager facade for SDK ``.stream(...)`` helpers."""

    def __init__(self, iterator_factory: Callable[[], Iterator[Any]]):
        self._iterator_factory = iterator_factory
        self._iterator: Optional[Iterator[Any]] = None

    def __enter__(self) -> Iterator[Any]:
        self._iterator = self._iterator_factory()
        return self._iterator

    def __exit__(self, _exc_type, _exc, _traceback) -> bool:
        close = getattr(self._iterator, "close", None)
        if callable(close):
            close()
        return False


class _LangChainRunnableWrapper:
    """Trace LangChain chat-model/runnable calls through the public wrapper."""

    def __init__(
        self,
        runnable: Any,
        tracer_instance: Tracer,
        model: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        self._runnable = runnable
        self._tracer = tracer_instance
        self._model = model or getattr(runnable, "model_name", None) or getattr(runnable, "model", None)
        self._metadata = metadata or {}
        self.auditagent = AuditAgentClientContext(
            tracer_instance,
            MultiAgentLogger(tracer_instance, provider="openai"),
            "langchain",
        )
        self._auditagent_wrapped = True

    def __getattr__(self, name: str) -> Any:
        return getattr(self._runnable, name)

    def bind_tools(self, tools: Any, **kwargs: Any) -> "_LangChainRunnableWrapper":
        return _LangChainRunnableWrapper(
            self._runnable.bind_tools(tools, **kwargs),
            self._tracer,
            self._model,
            self._metadata,
        )

    async def ainvoke(self, messages: Any, *args: Any, **kwargs: Any) -> Any:
        span = self._tracer.start_span(
            name=f"langchain.chat.{self._metadata.get('chatbot_node', 'invoke')}",
            span_type=SpanType.LLM,
            model=self._model,
            input_data={"message_count": len(messages) if hasattr(messages, "__len__") else None},
            metadata={"provider": "langchain", **self._metadata},
        )
        try:
            response = await self._runnable.ainvoke(messages, *args, **kwargs)
            _log_langchain_response(span, response)
            return response
        except Exception as exc:
            span.log(error=SpanError(str(exc), type(exc).__name__), stop_reason="error")
            raise
        finally:
            span.end()


def _log_langchain_response(span: Span, response: Any) -> None:
    usage = getattr(response, "usage_metadata", None) or {}
    response_metadata = getattr(response, "response_metadata", None) or {}
    token_usage = response_metadata.get("token_usage") or {}
    input_tokens = usage.get("input_tokens", token_usage.get("prompt_tokens"))
    output_tokens = usage.get("output_tokens", token_usage.get("completion_tokens"))
    total_tokens = usage.get("total_tokens", token_usage.get("total_tokens"))
    tool_calls = list(getattr(response, "tool_calls", None) or [])
    span.log(
        output_data={
            "content_length": len(str(getattr(response, "content", "") or "")),
            "tool_names": [call.get("name") for call in tool_calls],
        },
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        token_count=total_tokens,
        tool_calls=tool_calls,
        stop_reason=response_metadata.get("finish_reason") or "completed",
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


def _start_llm_span(
    tracer_instance: Tracer,
    name: str,
    provider: str,
    model: Optional[str],
    input_data: dict[str, Any],
) -> Span:
    return tracer_instance.start_span(
        name=name,
        span_type=SpanType.LLM,
        model=model,
        input_data=input_data,
        metadata={"provider": provider, "api": name},
    )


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


def wrap(
    client: Any,
    tracer: Optional[Tracer] = None,
    cost_calculator: Optional[Callable[..., Optional[float]]] = None,
    provider: Optional[str] = None,
    metadata: Optional[dict[str, Any]] = None,
    model: Optional[str] = None,
) -> Any:
    """Instrument a client in place and return it.

    Both regular ``create`` calls and streaming calls are captured. The
    returned client exposes ``client.auditagent.multi_agent`` for defining
    main-agent/subagent turns; those turns share the exact tracer used by the
    wrapped model methods.
    """
    if getattr(client, "_auditagent_wrapped", False):
        return client

    tracer_instance = tracer or _default_tracer
    if provider is None:
        if isinstance(client, OpenAI):
            provider = "openai"
        elif isinstance(client, Anthropic):
            provider = "anthropic"
        else:
            raise ValueError("Unsupported client type. Pass provider='openai' or provider='anthropic'.")
    provider = provider.lower()
    if provider == "langchain":
        return _LangChainRunnableWrapper(client, tracer_instance, model=model, metadata=metadata)
    if provider not in {"openai", "anthropic"}:
        raise ValueError("provider must be 'openai', 'anthropic', or 'langchain'")

    multi_agent = MultiAgentLogger(tracer_instance=tracer_instance, provider=provider)
    client.auditagent = AuditAgentClientContext(tracer_instance, multi_agent, provider)

    if provider == "openai":
        original_create = client.responses.create
        original_stream = getattr(client.responses, "stream", None)
        calculator = cost_calculator or _open_ai_estimate_cost

        @functools.wraps(original_create)
        def openai_create_wrapper(*args: Any, **kwargs: Any) -> Any:
            if args:
                return original_create(*args, **kwargs)
            if kwargs.get("stream") is True:
                return OpenAIStreamingInterceptor(
                    client,
                    tracer_instance=tracer_instance,
                    cost_calculator=calculator,
                    create_fn=original_create,
                ).create(**kwargs)
            return _openai_non_streaming(original_create, tracer_instance, calculator, kwargs)

        client.responses.create = openai_create_wrapper

        if callable(original_stream):
            @functools.wraps(original_stream)
            def openai_stream_wrapper(*args: Any, **kwargs: Any) -> _GeneratorStreamManager:
                if args:
                    raise TypeError("responses.stream accepts keyword arguments only")
                return _GeneratorStreamManager(
                    lambda: OpenAIStreamingInterceptor(
                        client,
                        tracer_instance=tracer_instance,
                        cost_calculator=calculator,
                        create_fn=original_create,
                    ).create(**{**kwargs, "stream": True})
                )

            client.responses.stream = openai_stream_wrapper

    else:
        original_create = client.messages.create
        original_stream = getattr(client.messages, "stream", None)
        calculator = cost_calculator or _anthropic_estimate_cost

        @functools.wraps(original_create)
        def anthropic_create_wrapper(*args: Any, **kwargs: Any) -> Any:
            if args:
                return original_create(*args, **kwargs)
            if kwargs.get("stream") is True:
                stream_kwargs = dict(kwargs)
                stream_kwargs.pop("stream", None)
                return AnthropicStreamingInterceptor(
                    client,
                    tracer_instance=tracer_instance,
                    cost_calculator=calculator,
                    stream_fn=original_stream,
                ).create(**stream_kwargs)
            return _anthropic_non_streaming(original_create, tracer_instance, calculator, kwargs)

        client.messages.create = anthropic_create_wrapper

        if callable(original_stream):
            @functools.wraps(original_stream)
            def anthropic_stream_wrapper(*args: Any, **kwargs: Any) -> _GeneratorStreamManager:
                if args:
                    raise TypeError("messages.stream accepts keyword arguments only")
                return _GeneratorStreamManager(
                    lambda: AnthropicStreamingInterceptor(
                        client,
                        tracer_instance=tracer_instance,
                        cost_calculator=calculator,
                        stream_fn=original_stream,
                    ).create(**kwargs)
                )

            client.messages.stream = anthropic_stream_wrapper

    client._auditagent_wrapped = True
    return client
