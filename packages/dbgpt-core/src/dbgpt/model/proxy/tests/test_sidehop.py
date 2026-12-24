from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from dbgpt.core import ModelMessage, ModelRequest
from dbgpt.model.proxy import SidehopLLMClient as LazySidehopLLMClient
from dbgpt.model.proxy.llms.sidehop import (
    _SIDEHOP_CONTEXT_LENGTHS,
    SIDEHOP_API_BASE,
    SidehopDeployModelParameters,
    SidehopLLMClient,
    sidehop_generate_stream,
)
from dbgpt.model.utils.provider_test import _build_test_request


def test_lazy_export():
    assert LazySidehopLLMClient is SidehopLLMClient


def test_probe_uses_default_url(monkeypatch):
    monkeypatch.delenv("SIDEHOP_API_BASE", raising=False)
    url, headers = _build_test_request("proxy/sidehop", "test-key", None)
    assert url == f"{SIDEHOP_API_BASE}/models"
    assert headers == {"Authorization": "Bearer test-key"}


def test_probe_respects_custom_api_base():
    url, headers = _build_test_request(
        "proxy/sidehop", "test-key", "https://custom.sidehop.com/v1/"
    )
    assert url == "https://custom.sidehop.com/v1/models"
    assert headers == {"Authorization": "Bearer test-key"}


def test_missing_api_key_raises(monkeypatch):
    monkeypatch.delenv("SIDEHOP_API_KEY", raising=False)
    with pytest.raises(ValueError, match="SIDEHOP_API_KEY"):
        SidehopLLMClient(openai_client=MagicMock())


@pytest.mark.asyncio
async def test_env_var_fallback_alias_and_context_length(monkeypatch):
    monkeypatch.setenv("SIDEHOP_API_KEY", "env-key")
    monkeypatch.delenv("SIDEHOP_API_BASE", raising=False)

    client = SidehopLLMClient(openai_client=MagicMock())
    assert client.default_model == "glm-5.3"
    assert client.context_length == 1_048_576
    models = await client.models()
    assert [m.model for m in models] == ["glm-5.3"]

    gpt_oss = SidehopLLMClient(
        model="gpt-oss-20b",
        openai_client=MagicMock(),
    )
    assert gpt_oss.context_length == 131_072

    deepseek = SidehopLLMClient(
        model="deepseek-v3.2",
        openai_client=MagicMock(),
    )
    assert deepseek.context_length == 163_840

    aliased = SidehopLLMClient(
        model="glm-5.3",
        model_alias="custom-glm",
        openai_client=MagicMock(),
    )
    aliased_models = await aliased.models()
    assert [m.model for m in aliased_models] == ["custom-glm"]


def test_registered_models_are_chat_models_only():
    names = set(_SIDEHOP_CONTEXT_LENGTHS)
    assert "glm-5.3" in names
    assert "kimi-k3.1-pro-abliterated" in names
    assert "jev-1.14" not in names


def test_deploy_parameters_defaults():
    params = SidehopDeployModelParameters(name="glm-5.3")
    assert params.provider == "proxy/sidehop"
    assert params.api_base == "${env:SIDEHOP_API_BASE:-https://api.sidehop.com/v1}"
    assert params.api_key == "${env:SIDEHOP_API_KEY}"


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

    client = SidehopLLMClient(
        api_key="test-key",
        model="kimi-k3.1-pro",
        openai_client=mock_openai,
    )
    proxy_model = SimpleNamespace(proxy_llm_client=client)
    params = {
        "messages": [ModelMessage(role="human", content="Say hello")],
        "model": "kimi-k3.1-pro",
        "temperature": 0.2,
    }

    outputs = [
        chunk
        async for chunk in sidehop_generate_stream(proxy_model, None, params, "cpu")
    ]

    assert outputs[0].text == "Hello "
    assert outputs[-1].text == "Hello world"
    assert outputs[-1].finish_reason == "stop"
    mock_openai.chat.completions.create.assert_awaited_once()
    call_kwargs = mock_openai.chat.completions.create.await_args.kwargs
    assert call_kwargs["model"] == "kimi-k3.1-pro"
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
    client = SidehopLLMClient(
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
    mock_openai.chat.completions.create.assert_awaited_once()
    call_kwargs = mock_openai.chat.completions.create.await_args.kwargs
    assert call_kwargs["model"] == "glm-5.3"
    assert call_kwargs["stream"] is False
    assert call_kwargs["messages"][-1]["content"] == "ping"

    failing_openai = MagicMock()
    failing_openai.chat.completions.create = AsyncMock(
        side_effect=RuntimeError("upstream failure")
    )
    failing_client = SidehopLLMClient(
        api_key="test-key",
        model="glm-5.3",
        openai_client=failing_openai,
    )
    err_out = await failing_client.generate(req)
    assert err_out.error_code == 1
    assert "upstream failure" in err_out.text
    failing_openai.chat.completions.create.assert_awaited_once()
    assert failing_openai.chat.completions.create.await_args.kwargs["stream"] is False
