from __future__ import annotations

import asyncio
import time
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.messages import HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from backend.chatbot.agent.graph import build_chat_graph
from backend.chatbot.agent import graph as graph_module


class ToolCallingFakeModel(BaseChatModel):
    responses: list[AIMessage]
    index: int = 0
    bound_tool_names: list[str] = []

    @property
    def _llm_type(self) -> str:
        return "tool-calling-fake"

    def bind_tools(self, tools: list[Any], **kwargs: Any):
        self.bound_tool_names = [tool.name for tool in tools]
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        response = self.responses[self.index]
        self.index += 1
        return ChatResult(generations=[ChatGeneration(message=response)])


def test_graph_executes_tools_and_remembers_thread_history() -> None:
    async def run() -> None:
        model = ToolCallingFakeModel(
            responses=[
                AIMessage(
                    content="",
                    tool_calls=[
                        {"name": "describe_log_schema", "args": {}, "id": "schema-call", "type": "tool_call"}
                    ],
                ),
                AIMessage(content="The approved log schema is available."),
                AIMessage(content="I can use the earlier schema context."),
            ]
        )
        graph = build_chat_graph(model=model, checkpointer=InMemorySaver())
        run_config = {"configurable": {"thread_id": "project-scoped-thread"}}
        base_state = {
            "project_id": "project-a",
            "selected_trace_id": None,
            "selected_span_id": None,
            "chart_result": None,
            "log_result": None,
            "citations": [],
            "tool_iterations": 0,
        }

        first = await graph.ainvoke(
            {**base_state, "messages": [{"role": "user", "content": "What fields exist?"}]}, run_config
        )
        second = await graph.ainvoke(
            {**base_state, "messages": [{"role": "user", "content": "Can you remember that?"}]}, run_config
        )

        assert "describe_log_schema" in model.bound_tool_names
        assert first["citations"] == ["Inspected the approved log schema."]
        assert second["messages"][-1].content == "I can use the earlier schema context."
        assert len(second["messages"]) >= 6

    asyncio.run(run())


def test_graph_supports_native_async_invocation() -> None:
    async def run() -> None:
        model = ToolCallingFakeModel(responses=[AIMessage(content="Async answer")])
        async with AsyncSqliteSaver.from_conn_string(":memory:") as checkpointer:
            await checkpointer.setup()
            graph = build_chat_graph(model=model, checkpointer=checkpointer)
            result = await graph.ainvoke(
                {
                    "messages": [{"role": "user", "content": "Hello"}],
                    "project_id": "project-a",
                    "selected_trace_id": None,
                    "selected_span_id": None,
                    "chart_result": None,
                    "log_result": None,
                    "citations": [],
                    "tool_iterations": 0,
                },
                {"configurable": {"thread_id": "async-thread"}},
            )
            assert result["messages"][-1].content == "Async answer"

    asyncio.run(run())


def test_graph_can_fork_from_an_older_checkpoint() -> None:
    async def run() -> None:
        model = ToolCallingFakeModel(
            responses=[
                AIMessage(content="First answer"),
                AIMessage(content="Second answer"),
                AIMessage(content="Forked answer"),
            ]
        )
        async with AsyncSqliteSaver.from_conn_string(":memory:") as checkpointer:
            await checkpointer.setup()
            graph = build_chat_graph(model=model, checkpointer=checkpointer)
            base_state = {
                "project_id": "project-a",
                "selected_trace_id": None,
                "selected_span_id": None,
                "chart_result": None,
                "log_result": None,
                "citations": [],
                "tool_iterations": 0,
            }
            run_config = {"configurable": {"thread_id": "fork-thread"}}

            await graph.ainvoke(
                {**base_state, "messages": [{"role": "user", "content": "First question"}]},
                run_config,
            )
            history = [snapshot async for snapshot in graph.aget_state_history(run_config)]
            fork_checkpoint_id = history[0].config["configurable"]["checkpoint_id"]

            await graph.ainvoke(
                {**base_state, "messages": [{"role": "user", "content": "Second question"}]},
                run_config,
            )
            forked = await graph.ainvoke(
                {**base_state, "messages": [{"role": "user", "content": "Forked question"}]},
                {"configurable": {"thread_id": "fork-thread", "checkpoint_id": fork_checkpoint_id}},
            )

            human_messages = [message.content for message in forked["messages"] if isinstance(message, HumanMessage)]
            assistant_messages = [message.content for message in forked["messages"] if isinstance(message, AIMessage)]

            assert human_messages == ["First question", "Forked question"]
            assert assistant_messages[-1] == "Forked answer"

    asyncio.run(run())


def test_independent_tool_calls_run_concurrently(monkeypatch) -> None:
    async def fake_execute_tool(call, state):
        await asyncio.sleep(0.2)
        return {"ok": call["id"]}, None, None, f"Evidence {call['id']}"

    monkeypatch.setattr(graph_module, "_execute_tool", fake_execute_tool)

    async def run() -> None:
        model = ToolCallingFakeModel(
            responses=[
                AIMessage(
                    content="",
                    tool_calls=[
                        {"name": "describe_log_schema", "args": {}, "id": "one", "type": "tool_call"},
                        {"name": "describe_log_schema", "args": {}, "id": "two", "type": "tool_call"},
                    ],
                ),
                AIMessage(content="Combined answer"),
            ]
        )
        graph = build_chat_graph(model=model, checkpointer=InMemorySaver())
        started = time.perf_counter()
        result = await graph.ainvoke(
            {
                "messages": [{"role": "user", "content": "Compare two things"}],
                "project_id": "project-a",
                "selected_trace_id": None,
                "selected_span_id": None,
                "chart_result": None,
                "log_result": None,
                "citations": [],
                "tool_iterations": 0,
            },
            {"configurable": {"thread_id": "parallel-tools"}},
        )
        elapsed = time.perf_counter() - started
        assert result["messages"][-1].content == "Combined answer"
        assert elapsed < 0.35

    asyncio.run(run())
