from __future__ import annotations

import asyncio

from langchain_core.messages import AIMessage

from backend.dev.dev_interceptor import DevChatbotInterceptor
from backend.logging_core.tracer import Tracer


class _FakeRunnable:
    async def ainvoke(self, _messages):
        return AIMessage(
            content="done",
            tool_calls=[{"name": "query_logs", "args": {"sql": "SELECT 1"}, "id": "call-1"}],
            usage_metadata={"input_tokens": 5, "output_tokens": 2, "total_tokens": 7},
            response_metadata={"finish_reason": "tool_calls"},
        )


def test_dev_interceptor_records_chatbot_model_and_tool_hierarchy() -> None:
    async def run() -> None:
        tracer = Tracer()
        interceptor = DevChatbotInterceptor(enabled=True, tracer=tracer, persist_locally=False)

        with interceptor.trace_request("project-a", "thread-a", "inspect") as handle:
            await interceptor.invoke_model(_FakeRunnable(), ["message"], node="agent")
            await interceptor.invoke_tool(
                {"name": "query_logs", "args": {"sql": "SELECT 1"}, "id": "call-1"},
                lambda: _async_value({"rows": 1}),
            )
            handle.output = {"tool_iterations": 1}

        spans = list(tracer._spans.values())
        root = next(span for span in spans if span.parent_span_id is None)
        model_span = next(span for span in spans if span.name == "langchain.chat.agent")
        tool_span = next(span for span in spans if span.name == "chatbot.tool.query_logs")

        assert handle.trace_id == str(root.trace_id)
        assert model_span.trace_id == root.trace_id == tool_span.trace_id
        assert root.name == "agent.AuditAgent Chatbot.turn"
        assert root.span_type.value == "function"
        assert model_span.metadata["project_id"] == "project-a"
        assert model_span.metadata["agent_name"] == "AuditAgent Chatbot"
        assert model_span.token_count == 7
        assert tool_span.parent_span_id == model_span.parent_span_id

    asyncio.run(run())


async def _async_value(value):
    return value


def test_disabled_dev_interceptor_is_a_noop() -> None:
    async def run() -> None:
        tracer = Tracer()
        interceptor = DevChatbotInterceptor(enabled=False, tracer=tracer, persist_locally=False)
        with interceptor.trace_request("project-a", "thread-a", "inspect") as handle:
            response = await interceptor.invoke_model(_FakeRunnable(), [], node="agent")
        assert response.content == "done"
        assert handle.trace_id is None
        assert tracer._spans == {}

    asyncio.run(run())
