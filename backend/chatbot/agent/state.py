from __future__ import annotations

from typing import Any, Annotated, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


def _append_citations(left: list[str], right: list[str]) -> list[str]:
    """Reducer that appends new citations to the existing list."""
    return left + right


def _keep_latest_int(left: int, right: int) -> int:
    """Reducer that keeps the latest (right) value for tool_iterations."""
    return right


class ChatState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    project_id: str
    selected_trace_id: str | None
    selected_span_id: str | None
    chart_result: dict[str, Any] | None
    log_result: dict[str, Any] | None
    citations: Annotated[list[str], _append_citations]
    tool_iterations: Annotated[int, _keep_latest_int]