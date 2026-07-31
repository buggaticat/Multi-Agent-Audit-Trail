from types import SimpleNamespace

from backend.logging_core.multi_agent_logging import MultiAgentLogger
from backend.logging_core.streamer.openai_streamer import OpenAIStreamingInterceptor
from backend.logging_core.tracer import Tracer, tracer as default_tracer


class _Responses:
    def create(self, **_kwargs):
        return iter(
            [
                {
                    "type": "response.created",
                    "response": {"id": "resp-1", "model": "gpt-test", "status": "in_progress"},
                },
                {
                    "type": "response.output_item.added",
                    "item": {
                        "id": "tool-item-1",
                        "type": "function_call",
                        "name": "lookup",
                        "call_id": "call-1",
                    },
                },
                {
                    "type": "response.output_item.done",
                    "item": {
                        "id": "tool-item-1",
                        "type": "function_call",
                        "name": "lookup",
                        "call_id": "call-1",
                        "status": "completed",
                    },
                },
                {
                    "type": "response.completed",
                    "response": {
                        "id": "resp-1",
                        "model": "gpt-test",
                        "status": "completed",
                        "usage": {"input_tokens": 4, "output_tokens": 2, "total_tokens": 6},
                    },
                },
            ]
        )


def test_multi_agent_logger_uses_the_configured_tracer_by_default():
    assert MultiAgentLogger().tracer is default_tracer


def test_subagent_stream_and_tools_share_the_orchestration_trace():
    tracer = Tracer()
    logger = MultiAgentLogger(tracer_instance=tracer, provider="openai")
    context = logger.start_orchestration("research")
    assert context.root_span is None
    logger.create_and_register_agent(context, "main", "Main", "orchestrator", "gpt-test")
    logger.create_and_register_agent(
        context,
        "researcher",
        "Researcher",
        "subagent",
        "gpt-test",
        parent_agent_id="main",
    )

    client = SimpleNamespace(responses=_Responses())
    streamer = OpenAIStreamingInterceptor(client, tracer_instance=tracer)

    with logger.agent_turn(context, "main", "main-turn") as main_turn:
        with logger.agent_turn(context, "researcher", "sub-turn") as subagent_turn:
            list(streamer.create(model="gpt-test", input="research this"))

    logger.finalize_orchestration(context)

    spans = list(tracer._spans.values())
    llm_span = next(span for span in spans if span.name == "openai.responses.create.stream")
    tool_span = next(span for span in spans if span.name == "lookup")

    assert subagent_turn.parent_span_id == main_turn.span_id
    assert llm_span.parent_span_id == subagent_turn.span_id
    assert tool_span.parent_span_id == llm_span.span_id
    assert {span.trace_id for span in spans} == {context.root_span.trace_id}
    assert {span.root_span_id for span in spans} == {context.root_span.span_id}

    # Agent identity propagates into model/tool descendants for attribution.
    assert llm_span.metadata["agent_id"] == "researcher"
    assert tool_span.metadata["agent_name"] == "Researcher"

    payload = tool_span.to_dict()
    assert payload["parent_span_id"] == str(llm_span.span_id)
    assert payload["root_span_id"] == str(context.root_span.span_id)


def test_streamer_accepts_an_explicit_parent_for_thread_boundaries():
    tracer = Tracer()
    logger = MultiAgentLogger(tracer_instance=tracer, provider="openai")
    context = logger.start_orchestration("threaded")
    assert context.root_span is None
    logger.create_and_register_agent(context, "worker", "Worker", "subagent", "gpt-test")
    worker_turn = logger.start_agent_turn(context, "worker", "turn-1")

    # parent_span is useful when a worker thread does not inherit ContextVars.
    client = SimpleNamespace(responses=_Responses())
    streamer = OpenAIStreamingInterceptor(
        client,
        tracer_instance=tracer,
        parent_span=worker_turn,
    )
    list(streamer.create(model="gpt-test", input="work"))

    llm_span = next(
        span for span in tracer._spans.values() if span.name == "openai.responses.create.stream"
    )
    assert llm_span.parent_span_id == worker_turn.span_id
    assert llm_span.metadata["agent_id"] == "worker"
