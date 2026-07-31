from __future__ import annotations

import pytest
from pydantic import ValidationError

from backend.chatbot.api.routes import _scoped_thread_id
from backend.chatbot.api.routes import _should_force_log_panel
from backend.chatbot.db.schemas import ChartRequest, ChatQueryRequest


def test_chart_contract_accepts_explicit_axes() -> None:
    request = ChartRequest(
        title="Calls by day",
        sql="SELECT day, call_count FROM llm_span_metrics_view",
        chart_type="line",
        x="day",
        y="call_count",
    )
    assert request.x == "day"


def test_chat_request_rejects_blank_message() -> None:
    with pytest.raises(ValidationError):
        ChatQueryRequest(thread_id="t", project_id="p", message="  ")


def test_thread_checkpoint_is_namespaced_by_project() -> None:
    assert _scoped_thread_id("project-a", "thread-1") != _scoped_thread_id("project-b", "thread-1")


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Show me the logs for this trace", True),
        ("Export the raw records", True),
        ("What caused the error?", False),
        ("Summarize the response quality", False),
    ],
)
def test_log_intent_detection(message: str, expected: bool) -> None:
    assert _should_force_log_panel(message) is expected
