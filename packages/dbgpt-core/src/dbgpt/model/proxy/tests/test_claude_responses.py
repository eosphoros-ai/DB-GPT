import json
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from dbgpt.core import ModelMessage, ModelRequest
from dbgpt.model.cluster.apiserver.api import APIServer
from dbgpt.model.proxy.llms.claude import ClaudeLLMClient


@pytest.fixture
def claude(monkeypatch):
    # Supply the base URL for branches where the constructor does not set it.
    monkeypatch.setattr(
        ClaudeLLMClient, "_api_base", "https://example.test", raising=False
    )
    sdk = SimpleNamespace(messages=SimpleNamespace(create=AsyncMock()))
    client = ClaudeLLMClient(client=sdk)
    request = ModelRequest.build_request(
        "claude-test", [ModelMessage.build_human_message("Hello")]
    )
    usage = SimpleNamespace(input_tokens=5, output_tokens=7)
    return client, request, sdk.messages, usage


@pytest.mark.asyncio
async def test_generate_maps_context_window_truncation(claude):
    client, request, messages, usage = claude
    messages.create.return_value = SimpleNamespace(
        content=[SimpleNamespace(type="text", text="Partial answer")],
        stop_reason="model_context_window_exceeded",
        usage=usage,
    )

    output = await client.generate(request)

    assert output.error_code == 0
    assert output.text == "Partial answer"
    assert output.finish_reason == "length"


@pytest.mark.parametrize("with_text", [False, True])
@pytest.mark.asyncio
async def test_tool_calls_survive_chat_completion_serialization(
    claude, monkeypatch, with_text
):
    client, request, messages, usage = claude
    content = [SimpleNamespace(type="text", text="Checking")] if with_text else []
    content.extend(
        [
            SimpleNamespace(
                type="tool_use", id="toolu_1", name="weather", input={"city": "Halifax"}
            ),
            SimpleNamespace(type="tool_use", id="toolu_2", name="clock", input={}),
        ]
    )
    response = SimpleNamespace(content=content, stop_reason="tool_use", usage=usage)
    messages.create.return_value = response

    async def text_stream():
        if with_text:
            yield "Checking"

    @asynccontextmanager
    async def stream(**kwargs):
        yield SimpleNamespace(
            text_stream=text_stream(),
            current_message_snapshot=response,
            get_final_message=AsyncMock(return_value=response),
        )

    messages.stream = stream
    server = APIServer()
    monkeypatch.setattr(
        server,
        "get_worker_manager",
        lambda: SimpleNamespace(
            generate=lambda _: client.generate(request),
            generate_stream=lambda _: client.generate_stream(request),
        ),
    )

    expected_calls = [
        {
            "id": "toolu_1",
            "type": "function",
            "function": {"name": "weather", "arguments": '{"city": "Halifax"}'},
        },
        {
            "id": "toolu_2",
            "type": "function",
            "function": {"name": "clock", "arguments": "{}"},
        },
    ]
    events = [
        event
        async for event in server.chat_completion_stream_generator("claude-test", {}, 1)
    ]
    assert events[-1].strip() == "data: [DONE]"
    choices = [
        json.loads(event.removeprefix("data: "))["choices"][0] for event in events[:-1]
    ]
    assert "".join((choice["delta"].get("content") or "") for choice in choices) == (
        "Checking" if with_text else ""
    )
    assert [
        choice["delta"]["tool_calls"]
        for choice in choices
        if "tool_calls" in choice["delta"]
    ] == [[dict(call, index=index) for index, call in enumerate(expected_calls)]]
    assert [
        choice["finish_reason"]
        for choice in choices
        if choice.get("finish_reason") is not None
    ] == ["tool_calls"]

    completion = await server.chat_completion_generate("claude-test", {}, 1)
    choice = completion.model_dump()["choices"][0]
    assert choice["finish_reason"] == "tool_calls"
    assert choice["message"]["tool_calls"] == expected_calls
