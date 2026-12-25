"""Tests for the Atlara proxy LLM client."""

import os
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from dbgpt.model.proxy.llms.atlara import (
    _ATLARA_CONTEXT_WINDOWS,
    _ATLARA_DEFAULT_API_BASE,
    _ATLARA_DEFAULT_MODEL,
    AtlaraDeployModelParameters,
    AtlaraLLMClient,
)

_LISTED_MODELS = [
    "DeepSeek-V4.1-Flash",
    "GLM-5.3",
    "deepseek/deepseek-v4-pro",
    "moonshotai/kimi-k3.1-pro",
    "meta-llama/llama-4-maverick",
    "qwen3.5:122b",
    "gemma4:26b",
    "NVIDIA-Nemotron-3-Ultra-550B-A55B",
]


def test_deploy_params_provider():
    assert AtlaraDeployModelParameters.provider == "proxy/atlara"


@pytest.mark.parametrize("model", _LISTED_MODELS)
def test_listed_models_are_registered(model):
    from dbgpt.model.adapter.base import get_model_adapter

    adapter = get_model_adapter("proxy/atlara", model)
    assert adapter is not None
    advertised = {
        name
        for metadata in adapter.supported_models()
        for name in (
            metadata.model if isinstance(metadata.model, list) else [metadata.model]
        )
    }
    assert model in advertised


@patch.dict(os.environ, {"ATLARA_API_KEY": "test-key"}, clear=False)
def test_defaults_come_from_environment():
    os.environ.pop("ATLARA_API_BASE", None)
    client = AtlaraLLMClient()
    assert client.default_model == _ATLARA_DEFAULT_MODEL
    assert client._init_params.api_base == _ATLARA_DEFAULT_API_BASE
    assert client._init_params.api_key == "test-key"


@patch.dict(
    os.environ,
    {"ATLARA_API_KEY": "test-key", "ATLARA_API_BASE": "http://localhost:27734/v1"},
)
def test_api_base_from_environment():
    assert AtlaraLLMClient()._init_params.api_base == "http://localhost:27734/v1"


def test_explicit_arguments_win():
    client = AtlaraLLMClient(api_key="arg-key", api_base="https://example.test/v1")
    assert client._init_params.api_key == "arg-key"
    assert client._init_params.api_base == "https://example.test/v1"


@patch.dict(os.environ, {}, clear=True)
def test_missing_api_key_raises_before_any_request():
    with pytest.raises(ValueError, match="ATLARA_API_KEY"):
        AtlaraLLMClient()


@pytest.mark.asyncio
@patch.dict(os.environ, {"ATLARA_API_KEY": "test-key"})
async def test_alias_follows_the_selected_model():
    client = AtlaraLLMClient(model="qwen3.5:122b")
    models = await client.models()
    assert [m.model for m in models] == ["qwen3.5:122b"]


@pytest.mark.asyncio
@patch.dict(os.environ, {"ATLARA_API_KEY": "test-key"})
async def test_explicit_alias_is_kept():
    client = AtlaraLLMClient(model="qwen3.5:122b", model_alias="my-qwen")
    models = await client.models()
    assert [m.model for m in models] == ["my-qwen"]


@pytest.mark.asyncio
@patch.dict(os.environ, {"ATLARA_API_KEY": "test-key"})
async def test_context_length_from_catalogue_override_and_fallback():
    listed = AtlaraLLMClient(model="qwen3.5:122b")
    assert await listed.get_context_length() == _ATLARA_CONTEXT_WINDOWS["qwen3.5:122b"]
    override = AtlaraLLMClient(model="qwen3.5:122b", context_length=32_768)
    assert await override.get_context_length() == 32_768
    unlisted = AtlaraLLMClient(model="some/unlisted-model")
    assert await unlisted.get_context_length() == 128 * 1024


def _chunk(content=None, tool_calls=None, finish_reason=None):
    delta = SimpleNamespace(content=content, tool_calls=tool_calls)
    return SimpleNamespace(
        usage=None,
        choices=[SimpleNamespace(delta=delta, finish_reason=finish_reason)],
    )


class _Stream:
    def __init__(self, chunks):
        self._chunks = list(chunks)

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self._chunks:
            raise StopAsyncIteration
        return self._chunks.pop(0)


@pytest.mark.asyncio
async def test_streamed_text_and_tool_calls():
    from dbgpt.core import ModelMessage, ModelRequest

    chunks = [
        _chunk(content="Checking"),
        _chunk(
            tool_calls=[
                {
                    "index": 0,
                    "id": "call_1",
                    "type": "function",
                    "function": {"name": "run_sql", "arguments": '{"sql": '},
                }
            ]
        ),
        _chunk(
            tool_calls=[{"index": 0, "function": {"arguments": '"select 1"}'}}],
            finish_reason="tool_calls",
        ),
    ]
    create = AsyncMock(return_value=_Stream(chunks))
    openai_client = SimpleNamespace(
        default_headers={},
        chat=SimpleNamespace(completions=SimpleNamespace(create=create)),
    )
    client = AtlaraLLMClient(api_key="test-key", openai_client=openai_client)
    request = ModelRequest(
        model="DeepSeek-V4.1-Flash",
        messages=[ModelMessage(role="human", content="count rows")],
    )
    outputs = [o async for o in client.generate_stream(request)]

    assert create.await_args.kwargs["model"] == "DeepSeek-V4.1-Flash"
    assert create.await_args.kwargs["stream"] is True
    final = outputs[-1]
    assert final.text == "Checking"
    assert final.finish_reason == "tool_calls"
    assert final.tool_calls[0]["id"] == "call_1"
    assert final.tool_calls[0]["function"]["name"] == "run_sql"
    assert final.tool_calls[0]["function"]["arguments"] == '{"sql": "select 1"}'
