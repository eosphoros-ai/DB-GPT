"""Tests for the Rapid-MLX proxy LLM client."""

import json
from collections.abc import AsyncIterator

import httpx
import pytest
from openai import APIError, AsyncAzureOpenAI, AsyncOpenAI

from dbgpt.core import ModelMessage, ModelMessageRoleType
from dbgpt.model.proxy import RapidMLXLLMClient
from dbgpt.model.proxy.llms.proxy_model import ProxyModel
from dbgpt.model.proxy.llms.rapidmlx import (
    RapidMLXDeployModelParameters,
    rapidmlx_generate_stream,
)


def test_rapidmlx_keyless_defaults(monkeypatch):
    monkeypatch.delenv("RAPIDMLX_API_KEY", raising=False)
    monkeypatch.delenv("RAPIDMLX_API_BASE", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    model = "mlx-community/Qwen3.5-4B-MLX-4bit"
    params = RapidMLXDeployModelParameters(name=model)
    assert params.provider == "proxy/rapidmlx"
    assert params.api_base == "${env:RAPIDMLX_API_BASE:-http://localhost:8000/v1}"
    assert params.api_key == "${env:RAPIDMLX_API_KEY:-}"

    client = RapidMLXLLMClient.new_client(params)
    assert client.client.api_key == "EMPTY"
    assert str(client.client.base_url).rstrip("/") == "http://localhost:8000/v1"
    assert client.default_model == model
    assert client.context_length == 32 * 1024


@pytest.mark.asyncio
async def test_rapidmlx_ignores_azure_api_type_from_environment(monkeypatch):
    monkeypatch.setenv("OPENAI_API_TYPE", "azure")
    monkeypatch.setenv("OPENAI_API_VERSION", "2024-10-21")

    params = RapidMLXDeployModelParameters(name="test-model")
    async with RapidMLXLLMClient.new_client(params).client as client:
        assert isinstance(client, AsyncOpenAI)
        assert not isinstance(client, AsyncAzureOpenAI)


def _content_event(text: str) -> str:
    chunk = {
        "id": "chatcmpl-test",
        "object": "chat.completion.chunk",
        "created": 0,
        "model": "test-model",
        "choices": [{"index": 0, "delta": {"content": text}, "finish_reason": None}],
    }
    return f"data: {json.dumps(chunk)}\n\n"


async def _stream_rapidmlx(response_body: str) -> AsyncIterator[str]:
    messages = [ModelMessage(role=ModelMessageRoleType.HUMAN, content="Hello")]

    def handle_request(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.path == "/v1/chat/completions"
        payload = json.loads(request.content)
        assert payload["model"] == "test-model"
        assert payload["stream"] is True
        assert payload["messages"] == [{"role": "user", "content": "Hello"}]
        return httpx.Response(
            200, headers={"Content-Type": "text/event-stream"}, text=response_body
        )

    async with AsyncOpenAI(
        api_key="test-key",
        base_url="http://localhost:8000/v1",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handle_request)),
        max_retries=0,
    ) as openai_client:
        client = RapidMLXLLMClient(model="test-model", openai_client=openai_client)
        model = ProxyModel(RapidMLXDeployModelParameters(name="test-model"), client)
        async for output in rapidmlx_generate_stream(
            model, None, {"messages": messages}, None
        ):
            yield output.text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("chunks", "expected"),
    [
        pytest.param(
            ["Hello", " world"], ["Hello", "Hello world", "Hello world"], id="ordered"
        ),
        pytest.param([], [], id="empty"),
    ],
)
async def test_rapidmlx_generate_stream(chunks, expected):
    response_body = "".join(map(_content_event, chunks)) + "data: [DONE]\n\n"
    assert [text async for text in _stream_rapidmlx(response_body)] == expected


@pytest.mark.asyncio
async def test_rapidmlx_generate_stream_propagates_error_after_partial_output():
    response_body = _content_event("Partial") + (
        'data: {"error": {"message": "stream interrupted"}}\n\n'
    )
    outputs = []
    with pytest.raises(APIError, match="stream interrupted"):
        async for text in _stream_rapidmlx(response_body):
            outputs.append(text)
    assert outputs == ["Partial"]
