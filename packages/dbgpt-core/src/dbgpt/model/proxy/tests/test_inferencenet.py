from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from dbgpt.core import ModelMessage, ModelRequest
from dbgpt.model.proxy import InferenceNetLLMClient as LazyInferenceNetLLMClient
from dbgpt.model.proxy.llms.inferencenet import (
    INFERENCE_NET_API_BASE,
    InferenceNetDeployModelParameters,
    InferenceNetLLMClient,
    inferencenet_generate_stream,
)
from dbgpt.model.utils.provider_test import _build_test_request


def test_lazy_export():
    assert LazyInferenceNetLLMClient is InferenceNetLLMClient


def test_probe_uses_default_url(monkeypatch):
    monkeypatch.delenv("INFERENCE_API_BASE", raising=False)
    url, headers = _build_test_request("proxy/inferencenet", "test-key", None)
    assert url == f"{INFERENCE_NET_API_BASE}/models"
    assert headers == {"Authorization": "Bearer test-key"}


def test_probe_respects_custom_api_base():
    url, headers = _build_test_request(
        "proxy/inferencenet", "test-key", "https://custom.inference.net/v1/"
    )
    assert url == "https://custom.inference.net/v1/models"
    assert headers == {"Authorization": "Bearer test-key"}


def test_missing_api_key_raises(monkeypatch):
    monkeypatch.delenv("INFERENCE_API_KEY", raising=False)
    with pytest.raises(ValueError, match="INFERENCE_API_KEY"):
        InferenceNetLLMClient(openai_client=MagicMock())


@pytest.mark.asyncio
async def test_env_var_fallback_alias_and_context_length(monkeypatch):
    monkeypatch.setenv("INFERENCE_API_KEY", "env-key")
    monkeypatch.delenv("INFERENCE_API_BASE", raising=False)

    client = InferenceNetLLMClient(
        model="kimi-k3.1-pro-cyber",
        openai_client=MagicMock(),
    )
    assert client.default_model == "kimi-k3.1-pro-cyber"
    assert client.context_length == 1_048_576
    models = await client.models()
    assert [m.model for m in models] == ["kimi-k3.1-pro-cyber"]

    schematron = InferenceNetLLMClient(
        model="inference-net/schematron-v2-turbo",
        openai_client=MagicMock(),
    )
    assert schematron.context_length == 128_000
    schematron_models = await schematron.models()
    assert [m.model for m in schematron_models] == ["inference-net/schematron-v2-turbo"]

    aliased = InferenceNetLLMClient(
        model="glm-5.3",
        model_alias="custom-glm",
        openai_client=MagicMock(),
    )
    aliased_models = await aliased.models()
    assert [m.model for m in aliased_models] == ["custom-glm"]


def test_deploy_parameters_defaults():
    params = InferenceNetDeployModelParameters(name="deepseek-v4.1-flash-1017")
    assert params.provider == "proxy/inferencenet"
    assert params.api_base == "${env:INFERENCE_API_BASE:-https://api.inference.net/v1}"
    assert params.api_key == "${env:INFERENCE_API_KEY}"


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

    client = InferenceNetLLMClient(
        api_key="test-key",
        model="kimi-k3.1-pro-cyber",
        openai_client=mock_openai,
    )
    proxy_model = SimpleNamespace(proxy_llm_client=client)
    params = {
        "messages": [ModelMessage(role="human", content="Say hello")],
        "model": "kimi-k3.1-pro-cyber",
        "temperature": 0.2,
    }

    outputs = [
        chunk
        async for chunk in inferencenet_generate_stream(
            proxy_model, None, params, "cpu"
        )
    ]

    assert outputs[0].text == "Hello "
    assert outputs[-1].text == "Hello world"
    assert outputs[-1].finish_reason == "stop"
    mock_openai.chat.completions.create.assert_awaited_once()
    call_kwargs = mock_openai.chat.completions.create.await_args.kwargs
    assert call_kwargs["model"] == "kimi-k3.1-pro-cyber"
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
    client = InferenceNetLLMClient(
        api_key="test-key",
        model="glm-5.3",
        openai_client=mock_openai,
    )
    req = ModelRequest(
        model="glm-5.3",
        messages=[ModelMessage(role="human", content="ping")],
    )
    out = await client.generate(req)
    assert out.text == "Done"
    assert out.error_code == 0

    failing_openai = MagicMock()
    failing_openai.chat.completions.create = AsyncMock(
        side_effect=RuntimeError("upstream failure")
    )
    failing_client = InferenceNetLLMClient(
        api_key="test-key",
        model="glm-5.3",
        openai_client=failing_openai,
    )
    err_out = await failing_client.generate(req)
    assert err_out.error_code == 1
    assert "upstream failure" in err_out.text
