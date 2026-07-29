from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import re
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request, status
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import StateSnapshot

from backend.chatbot.agent.graph import build_chat_graph
from backend.chatbot.agent.tools import fetch_log_records
from backend.chatbot.config import config
from backend.chatbot.dev_interceptor import get_dev_chatbot_interceptor
from backend.chatbot.db.schemas import ChatHistoryMessage, ChatHistoryResponse
from backend.chatbot.db.schemas import ChatQueryRequest, ChatQueryResponse
from backend.chatbot.db.schemas import LogPanelRequest

router = APIRouter(prefix="/api/chat", tags=["chatbot"])
logger = logging.getLogger(__name__)
_graph = None
_checkpoint_context: Any = None
_graph_lock = asyncio.Lock()
_LOG_INTENT_PATTERN = re.compile(
    r"\b("
    r"log(?:s)?"
    r"|span(?:s)?"
    r"|trace(?:s)?"
    r"|export(?:s|ed|ing)?"
    r"|raw record(?:s)?"
    r"|raw log(?:s)?"
    r")\b",
    re.IGNORECASE,
)


async def _get_graph():
    global _checkpoint_context, _graph
    if _graph is None:
        async with _graph_lock:
            if _graph is None:
                checkpoint_path = Path(config.checkpoint_path)
                checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
                checkpoint_context = AsyncSqliteSaver.from_conn_string(str(checkpoint_path))
                checkpointer = await checkpoint_context.__aenter__()
                try:
                    await checkpointer.setup()
                    graph = build_chat_graph(checkpointer=checkpointer)
                except Exception:
                    await checkpoint_context.__aexit__(None, None, None)
                    raise
                _checkpoint_context = checkpoint_context
                _graph = graph
    return _graph


async def close_chat_graph() -> None:
    global _checkpoint_context, _graph
    ctx, _checkpoint_context = _checkpoint_context, None
    _graph = None
    if ctx is not None:
        await ctx.__aexit__(None, None, None)


def _bearer_token(request: Request) -> str:
    header = request.headers.get("Authorization", "")
    return header[7:].strip() if header.lower().startswith("bearer ") else ""


def _authorize(request: Request) -> None:
    if not config.auth_required:
        return
    expected = config.shared_api_key
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Chatbot authentication is not configured.",
        )
    supplied = _bearer_token(request)
    if not supplied or not hmac.compare_digest(supplied.encode(), expected.encode()):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid chatbot API key.")


def _scoped_thread_id(project_id: str, thread_id: str) -> str:
    return hashlib.sha256(f"{project_id}\0{thread_id}".encode()).hexdigest()


def _message_text(message: Any) -> str:
    content = getattr(message, "content", None)
    if isinstance(content, str):
        return content
    chunks: list[str] = []
    for block in content or []:
        if isinstance(block, str):
            chunks.append(block)
        elif isinstance(block, dict) and isinstance(block.get("text"), str):
            chunks.append(block["text"])
    return "\n".join(chunks).strip()


def _checkpoint_id(snapshot: StateSnapshot) -> str | None:
    configurable = snapshot.config.get("configurable") if snapshot.config else None
    if not isinstance(configurable, dict):
        return None
    checkpoint_id = configurable.get("checkpoint_id")
    return str(checkpoint_id) if checkpoint_id else None


def _parent_checkpoint_id(snapshot: StateSnapshot) -> str | None:
    parent = snapshot.parent_config or {}
    configurable = parent.get("configurable") if isinstance(parent, dict) else getattr(parent, "configurable", None)
    if not isinstance(configurable, dict):
        return None
    checkpoint_id = configurable.get("checkpoint_id")
    return str(checkpoint_id) if checkpoint_id else None


def _visible_messages(snapshot: StateSnapshot) -> list[Any]:
    messages = snapshot.values.get("messages") or []
    return [message for message in messages if isinstance(message, (HumanMessage, AIMessage))]


async def _thread_history(project_id: str, thread_id: str) -> ChatHistoryResponse:
    graph = await _get_graph()
    graph_config = {"configurable": {"thread_id": _scoped_thread_id(project_id, thread_id)}}
    snapshots = [snapshot async for snapshot in graph.aget_state_history(graph_config)]
    if not snapshots:
        return ChatHistoryResponse(thread_id=thread_id)

    current_checkpoint_id = _checkpoint_id(snapshots[0])
    if current_checkpoint_id is None:
        return ChatHistoryResponse(thread_id=thread_id)

    checkpoint_lineage: set[str] = set()
    parent_by_checkpoint: dict[str, str] = {}
    for snapshot in snapshots:
        checkpoint_id = _checkpoint_id(snapshot)
        if not checkpoint_id:
            continue
        parent_checkpoint_id = _parent_checkpoint_id(snapshot)
        if parent_checkpoint_id:
            parent_by_checkpoint[checkpoint_id] = parent_checkpoint_id

    cursor = current_checkpoint_id
    while cursor and cursor not in checkpoint_lineage:
        checkpoint_lineage.add(cursor)
        cursor = parent_by_checkpoint.get(cursor)

    snapshots.reverse()

    messages: list[ChatHistoryMessage] = []
    visible_count = 0
    for snapshot in snapshots:
        snapshot_checkpoint_id = _checkpoint_id(snapshot)
        if snapshot_checkpoint_id not in checkpoint_lineage:
            continue
        current_visible = _visible_messages(snapshot)
        if len(current_visible) <= visible_count:
            continue

        checkpoint_id = snapshot_checkpoint_id or ""
        parent_checkpoint_id = _parent_checkpoint_id(snapshot)
        citations = list(snapshot.values.get("citations") or [])
        chart = _renderable_chart(snapshot.values.get("chart_result"))
        log_result = snapshot.values.get("log_result")

        for message in current_visible[visible_count:]:
            role = "user" if isinstance(message, HumanMessage) else "assistant"
            messages.append(
                ChatHistoryMessage(
                    id=str(getattr(message, "id", None) or f"{checkpoint_id}:{len(messages)}"),
                    role=role,  # type: ignore[arg-type]
                    text=_message_text(message),
                    checkpoint_id=checkpoint_id,
                    fork_from_checkpoint_id=parent_checkpoint_id if role == "user" else None,
                    citations=citations if role == "assistant" else [],
                    chart=chart if role == "assistant" else None,
                    log_panel=log_result if role == "assistant" else None,
                )
            )
        visible_count = len(current_visible)

    return ChatHistoryResponse(thread_id=thread_id, current_checkpoint_id=current_checkpoint_id, messages=messages)


def _renderable_chart(chart: dict[str, Any] | None) -> dict[str, Any] | None:
    """Do not send empty chart slots for text-only answers or stale tool output."""
    if not chart:
        return None
    traces = (chart.get("figure") or {}).get("data") or []
    for trace in traces:
        if trace.get("type") == "pie" and trace.get("labels") and trace.get("values"):
            return chart
        if trace.get("x") and trace.get("y"):
            return chart
    return None


def _used_tool_this_turn(messages: list[Any], tool_name: str) -> bool:
    last_user = max((index for index, item in enumerate(messages) if isinstance(item, HumanMessage)), default=-1)
    return any(isinstance(item, ToolMessage) and item.name == tool_name for item in messages[last_user + 1:])


def _should_force_log_panel(message: str) -> bool:
    lowered = message.lower()
    if not _LOG_INTENT_PATTERN.search(lowered):
        return False
    return any(
        phrase in lowered
        for phrase in (
            "show",
            "open",
            "view",
            "display",
            "inspect",
            "browse",
            "fetch",
            "get",
            "export",
            "download",
            "raw",
        )
    )


@router.post("/query", response_model=ChatQueryResponse)
async def query_chatbot(payload: ChatQueryRequest, request: Request) -> ChatQueryResponse:
    _authorize(request)
    if payload.fork_from_checkpoint_id:
        graph_input: dict[str, Any] = {
            "messages": [{"role": "user", "content": payload.message}],
        }
        graph_config = {
            "configurable": {
                "thread_id": _scoped_thread_id(payload.project_id, payload.thread_id),
                "checkpoint_id": payload.fork_from_checkpoint_id,
            },
            "recursion_limit": (config.max_tool_iterations * 2) + 6,
        }
    else:
        graph_input = {
            "messages": [{"role": "user", "content": payload.message}],
            "project_id": payload.project_id,
            "selected_trace_id": payload.selected_trace_id,
            "selected_span_id": payload.selected_span_id,
            "chart_result": None,
            "log_result": None,
            "citations": [],
            "tool_iterations": 0,
        }
        graph_config = {
            "configurable": {"thread_id": _scoped_thread_id(payload.project_id, payload.thread_id)},
            "recursion_limit": (config.max_tool_iterations * 2) + 6,
        }
    try:
        interceptor = get_dev_chatbot_interceptor()
        with interceptor.trace_request(
            payload.project_id,
            payload.thread_id,
            payload.message,
        ) as trace_handle:
            graph = await _get_graph()
            result = await graph.ainvoke(graph_input, graph_config)
            trace_handle.output = {
                "message_count": len(result.get("messages") or []),
                "tool_iterations": result.get("tool_iterations", 0),
            }
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Log-analysis agent request failed")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"The log-analysis agent could not complete the request ({type(exc).__name__}).",
        ) from exc

    final_message = next((item for item in reversed(result["messages"]) if isinstance(item, AIMessage)), None)
    if final_message is None:
        raise HTTPException(status_code=500, detail="The agent returned no answer.")
    messages = result.get("messages") or []
    chart_result = _renderable_chart(result.get("chart_result")) if _used_tool_this_turn(messages, "create_chart") else None
    log_result = result.get("log_result") if _used_tool_this_turn(messages, "extract_logs") else None
    if log_result is None and _should_force_log_panel(payload.message):
        log_result = await fetch_log_records(
            payload.project_id,
            LogPanelRequest(
                title="Fetched logs",
                trace_id=payload.selected_trace_id,
                span_id=payload.selected_span_id,
            ),
        )
    return ChatQueryResponse(
        answer=_message_text(final_message),
        chart=chart_result,
        log_panel=log_result,
        citations=result.get("citations", []),
        trace_id=trace_handle.trace_id,
    )


@router.get("/history", response_model=ChatHistoryResponse)
async def chat_history(thread_id: str, project_id: str, request: Request) -> ChatHistoryResponse:
    _authorize(request)
    return await _thread_history(project_id, thread_id)
