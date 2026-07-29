"""Wrapping logic for supported OpenAI and Anthropic clients."""

from __future__ import annotations

import functools
from dataclasses import dataclass
from typing import Any, Callable, Iterator, Optional

from anthropic import Anthropic
from openai import OpenAI

from .batch_interceptor import _anthropic_non_streaming, _openai_non_streaming
from .multi_agent_logging import MultiAgentLogger
from .streamer.anthropic_helper import _anthropic_estimate_cost
from .streamer.anthropic_streamer import AnthropicStreamingInterceptor
from .streamer.openai_helper import _open_ai_estimate_cost
from .streamer.openai_streamer import OpenAIStreamingInterceptor
from .tracer import Tracer, tracer as _default_tracer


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


def _wrap_openai_client(
    client: Any,
    tracer_instance: Tracer,
    cost_calculator: Optional[Callable[..., Optional[float]]],
) -> None:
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


def _wrap_anthropic_client(
    client: Any,
    tracer_instance: Tracer,
    cost_calculator: Optional[Callable[..., Optional[float]]],
) -> None:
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
    if provider not in {"openai", "anthropic"}:
        raise ValueError("provider must be 'openai' or 'anthropic'")

    multi_agent = MultiAgentLogger(tracer_instance=tracer_instance, provider=provider)
    client.auditagent = AuditAgentClientContext(tracer_instance, multi_agent, provider)

    if provider == "openai":
        _wrap_openai_client(client, tracer_instance, cost_calculator)
    else:
        _wrap_anthropic_client(client, tracer_instance, cost_calculator)

    client._auditagent_wrapped = True
    return client
