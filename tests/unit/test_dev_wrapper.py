from __future__ import annotations

import asyncio

from langchain_core.messages import AIMessage

from backend.dev.dev_wrapper import wrap
from backend.logging_core.tracer import Tracer


class _Runnable:
    async def ainvoke(self, _messages):
        return AIMessage(
            content="answer",
            usage_metadata={"input_tokens": 2, "output_tokens": 1, "total_tokens": 3},
        )


def test_dev_wrap_intercepts_langchain_async_runnable() -> None:
    async def run() -> None:
        tracer = Tracer()
        runnable = wrap(
            _Runnable(),
            tracer=tracer,
            model="gpt-test",
            metadata={"chatbot_node": "agent"},
        )
        response = await runnable.ainvoke(["hello"])
        assert response.content == "answer"
        span = next(iter(tracer._spans.values()))
        assert span.name == "langchain.chat.agent"
        assert span.token_count == 3

    asyncio.run(run())
