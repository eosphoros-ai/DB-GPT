from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from dbgpt.core import ModelMessage, ModelRequest
from dbgpt.model.proxy import FluenceLLMClient as LazyFluenceLLMClient
from dbgpt.model.proxy.llms.fluence import (
    FLUENCE_API_BASE_URL,
    FluenceDeployModelParameters,
    FluenceLLMClient,
    fluence_generate_stream,
)
from dbgpt.model.utils.provider_test import _build_test_request


def test_lazy_export():
    assert LazyFluenceLLMClient is FluenceLLMClient


def test_probe_uses_default_url(monkeypatch):
    monkeypatch.delenv("FLUENCE_API_BASE", raising=False)
    url, headers = _build_test_request("proxy/fluence", "test-key", None)
    assert url == f"{FLUENCE_API_BASE_URL}/models"
    assert headers == {"Authorization": "Bearer test-key"}


def test_probe_respects_custom_api_base():
    url, headers = _build_test_request(
        "proxy/fluence", "test-key", "https://custom.example.com/v1/"
    )
    assert url == "https://custom.example.com/v1/models"
    assert headers == {"Authorization": "Bearer test-key"}


def test_missing_api_key_raises(monkeypatch):
    monkeypatch.delenv("FLUENCE_API_KEY", raising=False)
    with pytest.raises(ValueError, match="FLUENCE_API_KEY"):
        FluenceLLMClient(openai_client=MagicMock())


@pytest.mark.asyncio
async def test_env_var_fallback_alias_and_context_length(monkeypatch):
    monkeypatch.setenv("FLUENCE_API_KEY", "env-key")
    monkeypatch.delenv("FLUENCE_API_BASE", raising=False)

    client = FluenceLLMClient(
        model="deepseek/deepseek-v4-pro",
        openai_client=MagicMock(),
    )
    assert client.default_model == "deepseek/deepseek-v4-pro"
    assert client.context_length == 1_048_576
    models = await client.models()
    assert [m.model for m in models] == ["deepseek/deepseek-v4-pro"]

    oss = FluenceLLMClient(
        model="openai/gpt-oss-20b",
        openai_client=MagicMock(),
    )
    assert oss.context_length == 131_072
    oss_models = await oss.models()
    assert [m.model for m in oss_models] == ["openai/gpt-oss-20b"]

    aliased = FluenceLLMClient(
        model="openai/gpt-oss-120b",
        model_alias="custom-oss",
        openai_client=MagicMock(),
    )
    aliased_models = await aliased.models()
    assert [m.model for m in aliased_models] == ["custom-oss"]


def test_deploy_parameters_defaults():
    params = FluenceDeployModelParameters(name="deepseek/deepseek-v4.1-flash")
    assert params.provider == "proxy/fluence"
    assert params.api_base == "${env:FLUENCE_API_BASE:-https://api.fluence.cloud/v1}"
    assert params.api_key == "${env:FLUENCE_API_KEY}"


@pytest.mark.asyncio
async def test_generate_stream_forwards_request_and_chunks():
    async def fake_stream():
        yield SimpleNamespace(
            choices=[
                SimpleNamespace(
                    delta=SimpleNamespace(content="Hello "), finish_reason=None
                )
            ],
            usage=None,
        )
        yield SimpleNamespace(
            choices=[
                SimpleNamespace(
                    delta=SimpleNamespace(content="world"), finish_reason="stop"
                )
            ],
            usage=None,
        )

    mock_openai = MagicMock()
    mock_openai.chat.completions.create = AsyncMock(return_value=fake_stream())

    client = FluenceLLMClient(
        api_key="test-key",
        model="deepseek/deepseek-v4-pro",
        openai_client=mock_openai,
    )
    proxy_model = SimpleNamespace(proxy_llm_client=client)
    params = {
        "messages": [ModelMessage(role="human", content="Say hello")],
        "model": "deepseek/deepseek-v4-pro",
        "temperature": 0.2,
    }

    outputs = [
        chunk
        async for chunk in fluence_generate_stream(proxy_model, None, params, "cpu")
    ]

    assert outputs[0].text == "Hello "
    assert outputs[-1].text == "Hello world"
    assert outputs[-1].finish_reason == "stop"
    mock_openai.chat.completions.create.assert_awaited_once()
    call_kwargs = mock_openai.chat.completions.create.await_args.kwargs
    assert call_kwargs["model"] == "deepseek/deepseek-v4-pro"
    assert call_kwargs["stream"] is True
    assert call_kwargs["temperature"] == 0.2
    assert call_kwargs["messages"][-1]["content"] == "Say hello"


@pytest.mark.asyncio
async def test_generate_returns_output_and_handles_error():
    mock_openai = MagicMock()
    mock_openai.chat.completions.create = AsyncMock(
        return_value=SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content="Done"),
                    finish_reason="stop",
                )
            ],
            usage=SimpleNamespace(dict=lambda: {"total_tokens": 5}),
        )
    )
    client = FluenceLLMClient(
        api_key="test-key",
        model="openai/gpt-oss-120b",
        openai_client=mock_openai,
    )
    req = ModelRequest(
        model="openai/gpt-oss-120b",
        messages=[ModelMessage(role="human", content="ping")],
    )
    out = await client.generate(req)
    assert out.text == "Done"
    assert out.error_code == 0

    failing_openai = MagicMock()
    failing_openai.chat.completions.create = AsyncMock(
        side_effect=RuntimeError("upstream failure")
    )
    failing_client = FluenceLLMClient(
        api_key="test-key",
        model="openai/gpt-oss-120b",
        openai_client=failing_openai,
    )
    err_out = await failing_client.generate(req)
    assert err_out.error_code == 1
    assert "upstream failure" in err_out.text
