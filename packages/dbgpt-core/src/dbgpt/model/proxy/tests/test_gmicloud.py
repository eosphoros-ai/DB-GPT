from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from dbgpt.core import ModelMessage, ModelRequest
from dbgpt.model.adapter.base import get_supported_models
from dbgpt.model.proxy import GMICloudLLMClient as LazyGMICloudLLMClient
from dbgpt.model.proxy.llms.gmicloud import (
    GMI_CLOUD_API_BASE,
    GMICloudDeployModelParameters,
    GMICloudLLMClient,
    gmicloud_generate_stream,
)
from dbgpt.model.utils.provider_test import _build_test_request


def test_lazy_export():
    assert LazyGMICloudLLMClient is GMICloudLLMClient


def test_probe_uses_default_url(monkeypatch):
    monkeypatch.delenv("GMI_API_BASE", raising=False)
    url, headers = _build_test_request("proxy/gmicloud", "test-key", None)
    assert url == "https://api.gmi-serving.com/v1/models"
    assert url == f"{GMI_CLOUD_API_BASE}/models"
    assert headers == {"Authorization": "Bearer test-key"}


def test_probe_respects_custom_api_base():
    url, headers = _build_test_request(
        "proxy/gmicloud", "test-key", "https://custom.gmi-serving.com/v1/"
    )
    assert url == "https://custom.gmi-serving.com/v1/models"
    assert headers == {"Authorization": "Bearer test-key"}


def test_missing_api_key_raises(monkeypatch):
    monkeypatch.delenv("GMI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="GMI_API_KEY"):
        GMICloudLLMClient(openai_client=MagicMock())


@pytest.mark.asyncio
async def test_env_var_fallback_alias_and_context_length(monkeypatch):
    monkeypatch.setenv("GMI_API_KEY", "env-key")
    monkeypatch.delenv("GMI_API_BASE", raising=False)

    client = GMICloudLLMClient(openai_client=MagicMock())
    assert client.default_model == "deepseek-ai/DeepSeek-V4-Flash"
    assert client.context_length == 1_048_575
    models = await client.models()
    assert [m.model for m in models] == ["deepseek-ai/DeepSeek-V4-Flash"]

    kimi = GMICloudLLMClient(model="moonshotai/Kimi-K2.6", openai_client=MagicMock())
    assert kimi.context_length == 65_536

    unknown = GMICloudLLMClient(model="vendor/new-model", openai_client=MagicMock())
    assert unknown.context_length == 8192

    aliased = GMICloudLLMClient(
        model="zai-org/GLM-5.2-FP8",
        model_alias="custom-glm",
        openai_client=MagicMock(),
    )
    aliased_models = await aliased.models()
    assert [m.model for m in aliased_models] == ["custom-glm"]


def test_ignores_azure_env_api_type(monkeypatch):
    from openai import AsyncAzureOpenAI

    monkeypatch.setenv("OPENAI_API_TYPE", "azure")
    monkeypatch.setenv("OPENAI_API_VERSION", "2024-02-01")
    monkeypatch.setenv("API_AZURE_DEPLOYMENT", "azure-deployment")
    monkeypatch.delenv("GMI_API_BASE", raising=False)

    params = GMICloudDeployModelParameters(
        name="deepseek-ai/DeepSeek-V4-Flash", api_key="test-key"
    )
    sdk = GMICloudLLMClient.new_client(params).client
    assert not isinstance(sdk, AsyncAzureOpenAI)
    assert str(sdk.base_url).rstrip("/") == GMI_CLOUD_API_BASE

    explicit = GMICloudLLMClient(api_key="test-key", api_type="azure")
    assert isinstance(explicit.client, AsyncAzureOpenAI)


def test_deploy_parameters_defaults():
    params = GMICloudDeployModelParameters(name="deepseek-ai/DeepSeek-V4-Flash")
    assert params.provider == "proxy/gmicloud"
    assert params.api_base == "${env:GMI_API_BASE:-https://api.gmi-serving.com/v1}"
    assert params.api_key == "${env:GMI_API_KEY}"


def test_supported_models_are_registered():
    models = {
        m.model: m
        for m in get_supported_models("llm")
        if m.provider == "proxy/gmicloud"
    }
    assert set(models) == {
        "deepseek-ai/DeepSeek-V4-Flash",
        "deepseek-ai/DeepSeek-V4-Pro",
        "Qwen/Qwen3.8-Flash",
        "moonshotai/Kimi-K2.6",
        "zai-org/GLM-5.2-FP8",
        "MiniMaxAI/MiniMax-M3",
    }
    for model in models.values():
        assert model.proxy is True
        assert model.function_calling is True
        assert model.max_output_length <= model.context_length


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

    client = GMICloudLLMClient(
        api_key="test-key",
        model="deepseek-ai/DeepSeek-V4-Pro",
        openai_client=mock_openai,
    )
    proxy_model = SimpleNamespace(proxy_llm_client=client)
    params = {
        "messages": [ModelMessage(role="human", content="Say hello")],
        "model": "deepseek-ai/DeepSeek-V4-Pro",
        "temperature": 0.2,
    }

    outputs = [
        chunk
        async for chunk in gmicloud_generate_stream(proxy_model, None, params, "cpu")
    ]

    assert outputs[0].text == "Hello "
    assert outputs[-1].text == "Hello world"
    assert outputs[-1].finish_reason == "stop"
    mock_openai.chat.completions.create.assert_awaited_once()
    call_kwargs = mock_openai.chat.completions.create.await_args.kwargs
    assert call_kwargs["model"] == "deepseek-ai/DeepSeek-V4-Pro"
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
    client = GMICloudLLMClient(
        api_key="test-key",
        model="zai-org/GLM-5.2-FP8",
        openai_client=mock_openai,
    )
    req = ModelRequest(
        model="zai-org/GLM-5.2-FP8",
        messages=[ModelMessage(role="human", content="ping")],
    )
    out = await client.generate(req)
    assert out.text == "Done"
    assert out.error_code == 0

    failing_openai = MagicMock()
    failing_openai.chat.completions.create = AsyncMock(
        side_effect=RuntimeError("upstream failure")
    )
    failing_client = GMICloudLLMClient(
        api_key="test-key",
        model="zai-org/GLM-5.2-FP8",
        openai_client=failing_openai,
    )
    err_out = await failing_client.generate(req)
    assert err_out.error_code == 1
    assert "upstream failure" in err_out.text
