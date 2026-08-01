from types import SimpleNamespace

from audit_trail import sdk
from backend.logging_core.tracer import Tracer
from backend.logging_core.wrapper import wrap


def _openai_events():
    return iter(
        [
            {
                "type": "response.created",
                "response": {"id": "resp-stream", "model": "gpt-test", "status": "in_progress"},
            },
            {
                "type": "response.output_item.added",
                "item": {
                    "id": "call-item",
                    "type": "function_call",
                    "name": "search",
                    "call_id": "call-1",
                },
            },
            {
                "type": "response.output_item.done",
                "item": {
                    "id": "call-item",
                    "type": "function_call",
                    "name": "search",
                    "call_id": "call-1",
                    "status": "completed",
                },
            },
            {
                "type": "response.completed",
                "response": {
                    "id": "resp-stream",
                    "model": "gpt-test",
                    "status": "completed",
                    "usage": {"input_tokens": 3, "output_tokens": 2, "total_tokens": 5},
                },
            },
        ]
    )


class _OpenAIResponses:
    def create(self, **kwargs):
        if kwargs.get("stream"):
            return _openai_events()
        return {
            "id": "resp-sync",
            "model": "gpt-test",
            "status": "completed",
            "usage": {"input_tokens": 4, "output_tokens": 2, "total_tokens": 6},
            "output": [
                {
                    "id": "message-1",
                    "type": "message",
                    "status": "completed",
                    "content": [{"type": "output_text", "text": "done"}],
                }
            ],
        }

    def stream(self, **_kwargs):
        raise AssertionError("wrap routes this helper through the interceptor")


def test_wrap_intercepts_openai_sync_streaming_and_subagent_spans():
    tracer = Tracer()
    client = SimpleNamespace(responses=_OpenAIResponses())
    assert wrap(client, tracer=tracer, provider="openai") is client
    assert wrap(client, tracer=tracer, provider="openai") is client  # idempotent

    logger = client.auditagent.multi_agent
    context = logger.start_orchestration("wrapped")
    assert context.root_span is None
    logger.create_and_register_agent(context, "main", "Main", "orchestrator", "gpt-test")
    logger.create_and_register_agent(
        context, "child", "Child", "subagent", "gpt-test", parent_agent_id="main"
    )

    with logger.agent_turn(context, "main", "turn-main"):
        with logger.agent_turn(context, "child", "turn-child") as child_turn:
            client.responses.create(model="gpt-test", input="sync")
            list(client.responses.create(model="gpt-test", input="stream", stream=True))
            with client.responses.stream(model="gpt-test", input="helper") as stream:
                list(stream)

    descendants = [span for span in tracer._spans.values() if span.metadata.get("agent_id") == "child"]
    assert any(span.name == "openai.responses.create" for span in descendants)
    assert sum(span.name == "openai.responses.create.stream" for span in descendants) == 2
    assert any(span.name == "search" for span in descendants)
    assert all(span.trace_id == context.root_span.trace_id for span in descendants)
    assert any(span.parent_span_id == child_turn.span_id for span in descendants)


class _AnthropicEnteredStream:
    def __iter__(self):
        return iter(
            [
                {
                    "type": "message_start",
                    "message": {"id": "msg-stream", "model": "claude-test", "role": "assistant"},
                },
                {
                    "type": "content_block_start",
                    "index": 0,
                    "content_block": {"type": "tool_use", "id": "tool-1", "name": "lookup"},
                },
                {
                    "type": "content_block_delta",
                    "index": 0,
                    "delta": {"type": "input_json_delta", "partial_json": '{"q":"x"}'},
                },
                {"type": "content_block_stop", "index": 0},
                {"type": "message_delta", "delta": {"stop_reason": "tool_use"}},
            ]
        )

    def get_final_message(self):
        return {
            "id": "msg-stream",
            "model": "claude-test",
            "stop_reason": "tool_use",
            "usage": {"input_tokens": 5, "output_tokens": 3},
            "content": [],
        }


class _AnthropicStreamManager:
    def __enter__(self):
        return _AnthropicEnteredStream()

    def __exit__(self, *_args):
        return False


class _AnthropicMessages:
    def create(self, **kwargs):
        assert not kwargs.get("stream")
        return {
            "id": "msg-sync",
            "model": "claude-test",
            "stop_reason": "end_turn",
            "usage": {"input_tokens": 4, "output_tokens": 2},
            "content": [{"type": "text", "text": "hello"}],
        }

    def stream(self, **_kwargs):
        return _AnthropicStreamManager()


def test_wrap_intercepts_anthropic_sync_and_streaming_calls():
    tracer = Tracer()
    client = SimpleNamespace(messages=_AnthropicMessages())
    wrap(client, tracer=tracer, provider="anthropic")

    client.messages.create(model="claude-test", messages=[], max_tokens=10)
    list(client.messages.create(model="claude-test", messages=[], max_tokens=10, stream=True))
    with client.messages.stream(model="claude-test", messages=[], max_tokens=10) as stream:
        list(stream)

    names = [span.name for span in tracer._spans.values()]
    assert "anthropic.messages.create" in names
    assert names.count("anthropic.messages.stream") == 2
    assert names.count("tool_use") == 2


def test_sdk_wrap_persists_to_configured_local_database(monkeypatch, tmp_path) -> None:
    database_path = tmp_path / "audit_trail.db"
    database_url = f"sqlite:///{database_path.as_posix()}"
    project_id = "sdk-wrap-project"
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("AUDIT_TRAIL_PROJECT_ID", project_id)

    tracer = Tracer()
    client = SimpleNamespace(responses=_OpenAIResponses())
    sdk.wrap(client, tracer=tracer, provider="openai")

    client.responses.create(model="gpt-test", input="sync")

    payload = sdk.list_logs(
        project_id=project_id,
        database_path=database_path,
        period="all",
    )
    assert payload["total"] == 2
    assert payload["trace_count"] == 1
    assert {item["name"] for item in payload["items"]} == {"openai.responses.create", "message"}
