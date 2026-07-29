"""Development-only self-observability for the AuditAgent chatbot.

This deliberately records the chatbot that investigates customer traces into
the same local trace database. Enable it only for development/testing with
``CHATBOT_TRACE_SELF=true``. Production deployments should leave it disabled
to avoid self-observation affecting analytics and chatbot queries.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Callable, Iterator

from backend.api.ingest import SpanPayload, _get_prev_hash, _upsert_trace, _write_span
from backend.chatbot.config import config
from backend.logging_core.multi_agent_logging import MultiAgentLogger
from backend.logging_core.tracer import Span, Tracer
from backend.logging_core.wrapper import intercept_tool_call, wrap
from database.database import SessionLocal


class _LocalDatabaseSender:
    """Synchronous development sink implementing the tracer sender contract."""

    def enqueue(self, span: Span) -> None:
        project_id = str((span.metadata or {}).get("project_id") or "default")
        payload = SpanPayload.model_validate(span.to_dict())
        with SessionLocal() as db:
            try:
                previous_hash = _get_prev_hash(payload.trace_id, db)
                _upsert_trace(payload, project_id, db)
                _write_span(payload, previous_hash, db)
                db.commit()
            except Exception:
                db.rollback()
                raise


@dataclass
class ChatTraceHandle:
    trace_id: str | None = None
    output: dict[str, Any] = field(default_factory=dict)


class DevChatbotInterceptor:
    """Captures chatbot request, model, and tool spans using AuditAgent spans."""

    def __init__(
        self,
        enabled: bool,
        tracer: Tracer | None = None,
        persist_locally: bool = True,
    ) -> None:
        self.enabled = enabled
        self.tracer = tracer or Tracer()
        if enabled and persist_locally:
            self.tracer.set_sender(_LocalDatabaseSender())
        self.multi_agent = MultiAgentLogger(self.tracer, provider="openai")

    @contextmanager
    def trace_request(
        self,
        project_id: str,
        thread_id: str,
        message: str,
    ) -> Iterator[ChatTraceHandle]:
        if not self.enabled:
            yield ChatTraceHandle()
            return

        context = self.multi_agent.start_orchestration(
            orchestration_id=f"chatbot:{thread_id}",
            workflow_name="auditagent.chatbot.query",
            input_data={"message_length": len(message)},
            metadata={
                "project_id": project_id,
                "source": "chatbot-self-observation",
                "development_only": True,
            },
        )
        self.multi_agent.create_and_register_agent(
            context,
            agent_id="auditagent-chatbot",
            agent_name="AuditAgent Chatbot",
            role="log-analysis-agent",
            model=config.model_name,
        )
        handle = ChatTraceHandle(trace_id=str(context.root_span.trace_id))
        try:
            with self.multi_agent.agent_turn(
                context,
                "auditagent-chatbot",
                f"query:{thread_id}",
                input_data={"message_length": len(message)},
            ):
                yield handle
        except Exception as exc:
            self.multi_agent.finalize_orchestration(context, error=exc)
            raise
        else:
            self.multi_agent.finalize_orchestration(context, output=handle.output)

    async def invoke_model(
        self,
        runnable: Any,
        messages: list[Any],
        *,
        node: str,
    ) -> Any:
        if not self.enabled:
            return await runnable.ainvoke(messages)
        wrapped = wrap(
            runnable,
            tracer=self.tracer,
            provider="langchain",
            model=config.model_name,
            metadata={"chatbot_node": node},
        )
        return await wrapped.ainvoke(messages)

    async def invoke_tool(
        self,
        call: dict[str, Any],
        operation: Callable[[], Any],
    ) -> Any:
        if not self.enabled:
            return await operation()
        return await intercept_tool_call(
            self.tracer,
            call,
            operation,
            name_prefix="chatbot.tool",
        )


_interceptor: DevChatbotInterceptor | None = None


def get_dev_chatbot_interceptor() -> DevChatbotInterceptor:
    global _interceptor
    if _interceptor is None:
        _interceptor = DevChatbotInterceptor(enabled=config.trace_self)
    return _interceptor
