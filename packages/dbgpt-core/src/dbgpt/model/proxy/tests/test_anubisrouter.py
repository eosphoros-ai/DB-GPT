from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from dbgpt.core import ModelMessage, ModelRequest
from dbgpt.model.proxy import AnubisRouterLLMClient as LazyAnubisRouterLLMClient
from dbgpt.model.proxy.llms.anubisrouter import (
    ANUBIS_ROUTER_API_BASE,
    AnubisRouterDeployModelParameters,
    AnubisRouterLLMClient,
    anubisrouter_generate_stream,
)
from dbgpt.model.utils.provider_test import _build_test_request

CONFIG_PATH = "configs/dbgpt-proxy-anubisrouter.toml"


def _find_config() -> Path:
    for parent in Path(__file__).resolve().parents:
        candidate = parent / CONFIG_PATH
        if candidate.is_file():
            return candidate
    pytest.skip(f"{CONFIG_PATH} is not available in this checkout")


def test_lazy_export():
    assert LazyAnubisRouterLLMClient is AnubisRouterLLMClient


def test_probe_uses_default_url(monkeypatch):
    monkeypatch.delenv("ANUBIS_ROUTER_API_BASE", raising=False)
    url, headers = _build_test_request("proxy/anubisrouter", "test-key", None)
    assert url == f"{ANUBIS_ROUTER_API_BASE}/models"
    assert headers == {"Authorization": "Bearer test-key"}


def test_probe_respects_custom_api_base():
    url, headers = _build_test_request(
        "proxy/anubisrouter", "test-key", "https://custom.anubisrouter.com/v1/"
    )
    assert url == "https://custom.anubisrouter.com/v1/models"
    assert headers == {"Authorization": "Bearer test-key"}


def test_missing_api_key_raises(monkeypatch):
    monkeypatch.delenv("ANUBIS_ROUTER_API_KEY", raising=False)
    with pytest.raises(ValueError, match="ANUBIS_ROUTER_API_KEY"):
        AnubisRouterLLMClient(openai_client=MagicMock())


@pytest.mark.asyncio
async def test_env_var_fallback_alias(monkeypatch):
    monkeypatch.setenv("ANUBIS_ROUTER_API_KEY", "env-key")
    monkeypatch.delenv("ANUBIS_ROUTER_API_BASE", raising=False)

    client = AnubisRouterLLMClient(
        model="anthropic/claude-haiku-5.5",
        openai_client=MagicMock(),
    )
    assert client.default_model == "anthropic/claude-haiku-5.5"
    models = await client.models()
    assert [m.model for m in models] == ["anthropic/claude-haiku-5.5"]

    aliased = AnubisRouterLLMClient(
        model="openai/gpt-6.2-sol",
        model_alias="custom-model",
        openai_client=MagicMock(),
    )
    aliased_models = await aliased.models()
    assert [m.model for m in aliased_models] == ["custom-model"]


def test_deploy_parameters_defaults():
    params = AnubisRouterDeployModelParameters(name="anthropic/claude-sonnet-5.5")
    assert params.provider == "proxy/anubisrouter"
    assert (
        params.api_base
        == "${env:ANUBIS_ROUTER_API_BASE:-https://api.anubisrouter.com/v1}"
    )
    assert params.api_key == "${env:ANUBIS_ROUTER_API_KEY}"


def test_config_structure():
    tomllib = pytest.importorskip("tomllib")
    with _find_config().open("rb") as f:
        config = tomllib.load(f)

    llms = config["models"]["llms"]
    assert len(llms) == 1
    llm = llms[0]
    assert llm["name"] == "${env:LLM_MODEL_NAME:-anthropic/claude-sonnet-5.5}"
    assert llm["provider"] == "proxy/anubisrouter"
    assert llm["api_base"] == "https://api.anubisrouter.com/v1"
    assert llm["api_key"] == "${env:ANUBIS_ROUTER_API_KEY}"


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

    client = AnubisRouterLLMClient(
        api_key="test-key",
        model="anthropic/claude-sonnet-5.5",
        openai_client=mock_openai,
    )
    proxy_model = SimpleNamespace(proxy_llm_client=client)
    params = {
        "messages": [ModelMessage(role="human", content="Say hello")],
        "model": "anthropic/claude-sonnet-5.5",
        "temperature": 0.2,
    }

    outputs = [
        chunk
        async for chunk in anubisrouter_generate_stream(
            proxy_model, None, params, "cpu"
        )
    ]

    assert outputs[0].text == "Hello "
    assert outputs[-1].text == "Hello world"
    assert outputs[-1].finish_reason == "stop"
    mock_openai.chat.completions.create.assert_awaited_once()
    call_kwargs = mock_openai.chat.completions.create.await_args.kwargs
    assert call_kwargs["model"] == "anthropic/claude-sonnet-5.5"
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
    client = AnubisRouterLLMClient(
        api_key="test-key",
        model="google/gemini-4-argon",
        openai_client=mock_openai,
    )
    req = ModelRequest(
        model="google/gemini-4-argon",
        messages=[ModelMessage(role="human", content="ping")],
    )
    out = await client.generate(req)
    assert out.text == "Done"
    assert out.error_code == 0

    failing_openai = MagicMock()
    failing_openai.chat.completions.create = AsyncMock(
        side_effect=RuntimeError("upstream failure")
    )
    failing_client = AnubisRouterLLMClient(
        api_key="test-key",
        model="google/gemini-4-argon",
        openai_client=failing_openai,
    )
    err_out = await failing_client.generate(req)
    assert err_out.error_code == 1
    assert "upstream failure" in err_out.text
