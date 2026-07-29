"""Development-only LangChain instrumentation for chatbot self-observation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from backend.logging_core.multi_agent_logging import MultiAgentLogger
from backend.logging_core.tracer import Span, SpanError, SpanType, Tracer, tracer as _default_tracer


@dataclass(frozen=True)
class AuditAgentClientContext:
    """Instrumentation handles attached to a wrapped client as ``auditagent``."""

    tracer: Tracer
    multi_agent: MultiAgentLogger
    provider: str


class _LangChainRunnableWrapper:
    """Trace LangChain chat-model/runnable calls for development only."""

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


def wrap(
    client: Any,
    tracer: Optional[Tracer] = None,
    provider: Optional[str] = None,
    metadata: Optional[dict[str, Any]] = None,
    model: Optional[str] = None,
) -> Any:
    """Instrument a LangChain runnable in place and return it."""
    if getattr(client, "_auditagent_wrapped", False):
        return client

    if provider is not None and provider.lower() != "langchain":
        raise ValueError("dev wrapper only supports provider='langchain'")

    tracer_instance = tracer or _default_tracer
    return _LangChainRunnableWrapper(client, tracer_instance, model=model, metadata=metadata)
