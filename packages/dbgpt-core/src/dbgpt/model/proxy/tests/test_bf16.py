"""Exercise the BF16.ai registration without making network requests."""

import json
from pathlib import Path

import httpx
import pytest

from dbgpt.configs.model_config import ROOT_PATH
from dbgpt.core import ModelMessage, ModelRequest
from dbgpt.model import scan_model_providers
from dbgpt.model.adapter.base import get_model_adapter
from dbgpt.model.parameter import ModelsDeployParameters
from dbgpt.model.proxy import BF16LLMClient, OpenAILLMClient
from dbgpt.model.utils.llm_utils import list_supported_models
from dbgpt.model.utils.provider_test import _build_test_request
from dbgpt.util.configure import ConfigurationManager

_QWEN = "qwen/qwen4-35b-a3b-uncensored"
_DEEPSEEK = "deepseek/deepseek-v4.1-flash-uncensored"


def _load_example():
    scan_model_providers()
    config = ConfigurationManager.from_file(
        Path(ROOT_PATH) / "configs" / "dbgpt-proxy-bf16.toml"
    )
    return config.parse_config(ModelsDeployParameters, prefix="models")


def test_provider_registration(monkeypatch):
    monkeypatch.delenv("BF16_API_BASE", raising=False)
    scan_model_providers()
    models = [m for m in list_supported_models() if m.provider == "proxy/bf16"]
    assert {(m.worker_type, m.model) for m in models} == {
        ("llm", _QWEN),
        ("llm", _DEEPSEEK),
    }
    assert _build_test_request("proxy/bf16", "test-key", None) == (
        "https://api.bf16.ai/v1/models",
        {"Authorization": "Bearer test-key"},
    )
    assert (
        get_model_adapter("proxy/openai").model_param_class()
        is OpenAILLMClient.param_class()
    )


def test_missing_key_does_not_use_openai_credentials(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "other-provider")
    monkeypatch.delenv("BF16_API_KEY", raising=False)
    with pytest.raises(ValueError, match="BF16_API_KEY"):
        _load_example()
    with pytest.raises(ValueError, match="BF16_API_KEY"):
        BF16LLMClient()
    with pytest.raises(ValueError, match="BF16_API_KEY"):
        BF16LLMClient(api_key=" ")


@pytest.fixture
def mock_http(monkeypatch):
    """Intercept the real SDK at the HTTP transport boundary."""
    requests = []
    responses = []

    async def handle(self, request):
        requests.append(request)
        return responses.pop(0)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", handle)
    return requests, responses


@pytest.mark.asyncio
async def test_example_chat_and_error(monkeypatch, mock_http):
    monkeypatch.setenv("BF16_API_KEY", "test-key")
    monkeypatch.delenv("BF16_MODEL", raising=False)
    monkeypatch.delenv("BF16_API_BASE", raising=False)
    monkeypatch.setenv("OPENAI_API_TYPE", "azure")
    monkeypatch.setenv("OPENAI_API_BASE", "https://other.example/v1")
    models = _load_example()
    assert not models.embeddings and not models.rerankers
    (params,) = models.llms
    assert params.provider == "proxy/bf16"
    assert params.name == _QWEN
    adapter = get_model_adapter(params.provider, params.name)
    model, _ = adapter.load_from_params(params)
    client = model.proxy_llm_client
    assert isinstance(client, BF16LLMClient)
    assert client.context_length == 1_048_576
    assert [m.model for m in await client.models()] == [_QWEN]
    requests, responses = mock_http
    message = {"role": "assistant", "content": "3"}
    responses.extend(
        [
            httpx.Response(
                200,
                json={
                    "choices": [{"message": message, "finish_reason": "stop"}],
                    "usage": {"total_tokens": 5},
                },
            ),
            httpx.Response(401, json={"error": {"message": "invalid key"}}),
        ]
    )
    request = ModelRequest(
        model=params.name, messages=[ModelMessage(role="human", content="Sum 1 and 2")]
    )
    async with client.client:
        result = await client.generate(request)
        assert result.error_code == 0
        assert result.text == "3"
        assert result.usage["total_tokens"] == 5
        assert (await client.generate(request)).error_code == 1

    assert len(requests) == 2
    assert requests[0].url == "https://api.bf16.ai/v1/chat/completions"
    assert requests[0].headers["authorization"] == "Bearer test-key"
    body = json.loads(requests[0].content)
    assert body["model"] == _QWEN
    assert body["stream"] is False
    assert body["messages"] == [{"role": "user", "content": "Sum 1 and 2"}]


@pytest.mark.asyncio
async def test_stream_and_empty_stream(monkeypatch, mock_http):
    monkeypatch.setenv("BF16_API_KEY", "test-key")
    monkeypatch.setenv("BF16_API_BASE", "https://gateway.example/v1/")
    monkeypatch.setenv("BF16_MODEL", _DEEPSEEK)
    (params,) = _load_example().llms
    assert params.name == _DEEPSEEK
    params.backend = params.name
    params.name = "local-alias"
    params.context_length = 8192
    adapter = get_model_adapter(params.provider, params.name)
    model, tokenizer = adapter.load_from_params(params)
    assert model.proxy_llm_client.context_length == 8192
    stream = adapter.get_async_generate_stream_function(model, None)
    request = {"messages": [ModelMessage(role="human", content="Count to two")]}
    requests, responses = mock_http
    for events in [
        'data: {"choices":[{"delta":{"content":"1"}}]}\n\n'
        'data: {"choices":[{"delta":{"content":"2"},"finish_reason":"stop"}]}\n\n',
        "",
    ]:
        responses.append(
            httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                text=events + "data: [DONE]\n\n",
            )
        )
    async with model.proxy_llm_client.client:
        chunks = [c async for c in stream(model, tokenizer, request, "cpu")]
        assert chunks[0].text == "1"
        assert chunks[-1].text == "12"
        assert chunks[-1].finish_reason == "stop"
        assert [c async for c in stream(model, tokenizer, request, "cpu")] == []

    assert len(requests) == 2
    assert requests[0].url == "https://gateway.example/v1/chat/completions"
    body = json.loads(requests[0].content)
    assert body["model"] == _DEEPSEEK
    assert body["stream"] is True
