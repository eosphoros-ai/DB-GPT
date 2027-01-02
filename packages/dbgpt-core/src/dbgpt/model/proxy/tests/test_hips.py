from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from dbgpt.core import ModelMessage
from dbgpt.model.adapter.base import get_supported_models
from dbgpt.model.proxy import HipsLLMClient as LazyHipsLLMClient
from dbgpt.model.proxy.llms.hips import (
    HIPS_API_BASE,
    HipsDeployModelParameters,
    HipsLLMClient,
    hips_generate_stream,
)
from dbgpt.model.utils.models_dev import get_models_dev_models
from dbgpt.model.utils.provider_test import _build_test_request


def test_lazy_export():
    assert LazyHipsLLMClient is HipsLLMClient


def test_probe_uses_default_url(monkeypatch):
    monkeypatch.delenv("HIPS_API_BASE", raising=False)
    url, headers = _build_test_request("proxy/hips", "test-key", None)
    assert url == f"{HIPS_API_BASE}/models"
    assert headers == {"Authorization": "Bearer test-key"}


def test_catalog_is_listed():
    catalog = get_models_dev_models("proxy/hips")
    assert catalog[0]["model"] == "deepseek-v4.1-flash"
    assert all(m["function_calling"] for m in catalog)
    listed = [
        m.model for m in get_supported_models("llm") if m.provider == "proxy/hips"
    ]
    assert listed == [m["model"] for m in catalog]


def test_missing_api_key_raises(monkeypatch):
    monkeypatch.delenv("HIPS_API_KEY", raising=False)
    with pytest.raises(ValueError, match="HIPS_API_KEY"):
        HipsLLMClient(openai_client=MagicMock())


@pytest.mark.asyncio
async def test_env_var_fallback_and_context_length(monkeypatch):
    monkeypatch.setenv("HIPS_API_KEY", "env-key")
    monkeypatch.delenv("HIPS_API_BASE", raising=False)

    client = HipsLLMClient(openai_client=MagicMock())
    assert client.default_model == "deepseek-v4.1-flash"
    assert client.context_length == 1_048_576

    unknown = HipsLLMClient(model="a-new-model", openai_client=MagicMock())
    assert unknown.context_length == 131_072
    assert [m.model for m in await unknown.models()] == ["a-new-model"]


def test_deploy_parameters_defaults():
    params = HipsDeployModelParameters(name="deepseek-v4.1-flash")
    assert params.provider == "proxy/hips"
    assert params.api_base == "${env:HIPS_API_BASE:-https://ai.hips.com/v1}"
    assert params.api_key == "${env:HIPS_API_KEY}"


@pytest.mark.asyncio
async def test_generate_stream_forwards_request_and_chunks():
    async def fake_stream():
        for text, finish_reason in (("Hello ", None), ("world", "stop")):
            yield SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        delta=SimpleNamespace(content=text),
                        finish_reason=finish_reason,
                    )
                ],
                usage=None,
            )

    mock_openai = MagicMock()
    mock_openai.chat.completions.create = AsyncMock(return_value=fake_stream())

    client = HipsLLMClient(
        api_key="test-key",
        model="deepseek-v4.1-flash",
        openai_client=mock_openai,
    )
    params = {
        "messages": [ModelMessage(role="human", content="Say hello")],
        "model": "deepseek-v4.1-flash",
        "temperature": 0.2,
    }

    outputs = [
        chunk
        async for chunk in hips_generate_stream(
            SimpleNamespace(proxy_llm_client=client), None, params, "cpu"
        )
    ]

    assert outputs[-1].text == "Hello world"
    assert outputs[-1].finish_reason == "stop"
    call_kwargs = mock_openai.chat.completions.create.await_args.kwargs
    assert call_kwargs["model"] == "deepseek-v4.1-flash"
    assert call_kwargs["stream"] is True
    assert call_kwargs["temperature"] == 0.2
