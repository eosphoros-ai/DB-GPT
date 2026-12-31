"""Exercise both output shapes through the cached chat DAG."""

import pytest

from dbgpt import SystemApp
from dbgpt.core import ModelMessage, ModelOutput, ModelRequest
from dbgpt.storage.cache.manager import initialize_cache
from dbgpt.util.executor_utils import DefaultExecutorFactory
from dbgpt_app.scene.operators.app_operator import build_cached_chat_operator


@pytest.mark.asyncio
@pytest.mark.parametrize("stream_first", [False, True])
async def test_cached_chat_separates_stream_and_single_outputs(stream_first):
    calls = []

    class Client:
        async def generate(self, request):
            calls.append("single")
            return ModelOutput.build("answer")

        async def generate_stream(self, request):
            calls.append("stream")
            yield ModelOutput.build("part")
            yield ModelOutput.build("answer")

    app = SystemApp()
    initialize_cache(app, "memory", 1, "")
    request = ModelRequest.build_request(
        "model",
        [ModelMessage.build_human_message("hello")],
        context={"cache_enable": True},
    )
    client = Client()
    with app.register(DefaultExecutorFactory).create():
        for stream in [stream_first, not stream_first] * 2:
            operator = build_cached_chat_operator(client, stream, app)
            if stream:
                try:
                    outputs = await operator.call_stream(call_data=request)
                    texts = [output.text async for output in outputs]
                    assert texts == ["part", "answer"]
                finally:
                    await operator.dag._after_dag_end()
            else:
                output = await operator.call(call_data=request)
                assert output.text == "answer"

    assert sorted(calls) == ["single", "stream"]
