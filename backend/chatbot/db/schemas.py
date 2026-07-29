from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ChatQueryRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    thread_id: str = Field(min_length=1, max_length=128)
    project_id: str = Field(min_length=1, max_length=128)
    message: str = Field(min_length=1, max_length=20_000)
    fork_from_checkpoint_id: str | None = Field(default=None, max_length=128)
    selected_trace_id: str | None = Field(default=None, max_length=128)
    selected_span_id: str | None = Field(default=None, max_length=128)


class LogPanelRequest(BaseModel):
    title: str = Field(default="Logs", max_length=200)
    trace_id: str | None = Field(default=None, max_length=128)
    span_id: str | None = Field(default=None, max_length=128)
    event_type: str | None = Field(default=None, max_length=64)
    limit: int = Field(default=50, ge=1, le=500)


class ChartRequest(BaseModel):
    title: str = Field(max_length=200)
    sql: str = Field(min_length=1, max_length=20_000)
    chart_type: Literal["line", "bar", "scatter", "pie"]
    x: str = Field(min_length=1, max_length=128)
    y: str = Field(min_length=1, max_length=128)
    color: str | None = Field(default=None, max_length=128)


class ChatQueryResponse(BaseModel):
    answer: str
    trace_id: str | None = None
    chart: dict[str, Any] | None = None
    log_panel: dict[str, Any] | None = None
    citations: list[str] = Field(default_factory=list)


class ChatHistoryMessage(BaseModel):
    id: str
    role: Literal["assistant", "user"]
    text: str
    checkpoint_id: str
    fork_from_checkpoint_id: str | None = None
    citations: list[str] = Field(default_factory=list)
    chart: dict[str, Any] | None = None
    log_panel: dict[str, Any] | None = None


class ChatHistoryResponse(BaseModel):
    thread_id: str
    current_checkpoint_id: str | None = None
    messages: list[ChatHistoryMessage] = Field(default_factory=list)
