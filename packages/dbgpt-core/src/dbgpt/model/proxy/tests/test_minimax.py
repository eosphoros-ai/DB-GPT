"""Tests for MiniMax proxy LLM client."""

import os
from unittest.mock import patch

import pytest

from dbgpt.core import ModelRequest
from dbgpt.core.interface.message import ModelMessage
from dbgpt.model.adapter.base import get_model_adapter
from dbgpt.model.proxy.llms.chatgpt import OpenAILLMClient
from dbgpt.model.proxy.llms.minimax import (
    _DEFAULT_MODEL,
    MiniMaxDeployModelParameters,
    MiniMaxLLMClient,
)


class TestMiniMaxDefaults:
    """Test MiniMax default model configuration."""

    def test_default_model_is_m3(self):
        assert _DEFAULT_MODEL == "MiniMax-M3"

    @patch.dict(os.environ, {"MINIMAX_API_KEY": "test-key"})
    def test_client_default_model(self):
        client = MiniMaxLLMClient()
        assert client.default_model == "MiniMax-M3"

    @patch.dict(os.environ, {"MINIMAX_API_KEY": "test-key"})
    def test_client_custom_model(self):
        client = MiniMaxLLMClient(model="MiniMax-M2.7")
        assert client.default_model == "MiniMax-M2.7"

    def test_deploy_params_provider(self):
        assert MiniMaxDeployModelParameters.provider == "proxy/minimax"


class TestMiniMaxModelList:
    """Test MiniMax model registration."""

    def test_model_list_contains_m3(self):
        # Import triggers registration
        from dbgpt.model.adapter.base import get_model_adapter

        adapter = get_model_adapter("proxy/minimax", "MiniMax-M3")
        assert adapter is not None

    def test_model_list_contains_m27(self):
        from dbgpt.model.adapter.base import get_model_adapter

        adapter = get_model_adapter("proxy/minimax", "MiniMax-M2.7")
        assert adapter is not None

    def test_model_list_contains_m27_highspeed(self):
        from dbgpt.model.adapter.base import get_model_adapter

        adapter = get_model_adapter("proxy/minimax", "MiniMax-M2.7-highspeed")
        assert adapter is not None


class TestMiniMaxTemperatureClamping:
    """Test temperature clamping behavior."""

    @patch.dict(os.environ, {"MINIMAX_API_KEY": "test-key"})
    def test_valid_temperature_passthrough(self):
        from dbgpt.core import ModelMessage, ModelRequest

        client = MiniMaxLLMClient()
        request = ModelRequest(
            model="MiniMax-M3",
            messages=[ModelMessage(role="user", content="hi")],
            temperature=0.5,
        )
        payload = client._build_request(request)
        assert payload["temperature"] == 0.5

    @patch.dict(os.environ, {"MINIMAX_API_KEY": "test-key"})
    def test_high_temperature_clamped(self):
        from dbgpt.core import ModelMessage, ModelRequest

        client = MiniMaxLLMClient()
        request = ModelRequest(
            model="MiniMax-M3",
            messages=[ModelMessage(role="user", content="hi")],
            temperature=2.0,
        )
        payload = client._build_request(request)
        assert payload["temperature"] == 1.0


def test_m4_catalog_limits_and_efforts():
    adapter = get_model_adapter("proxy/minimax", "MiniMax-M4")
    m4 = next(m for m in adapter.supported_models() if m.model == "MiniMax-M4")
    assert (m4.context_length, m4.max_output_length) == (1_000_000, 262_144)
    assert m4.function_calling
    assert m4.metadata["reasoning_variants"] == [
        "low",
        "medium",
        "high",
        "xhigh",
        "max",
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("context", [None, 64_000])
async def test_m4_deployed_metadata_respects_configured_window(context):
    client = MiniMaxLLMClient(
        model="MiniMax-M4",
        model_alias="team-chat",
        context_length=context,
        api_key="test-key",
    )
    (metadata,) = await client.models()
    assert metadata.model == "team-chat"
    assert metadata.context_length == (context or 1_000_000)
    assert metadata.max_output_length == 262_144
    assert metadata.function_calling


@pytest.mark.parametrize("effort", [None, "low", "medium", "high", "xhigh", "max"])
def test_m4_deployment_forwards_only_the_configured_effort(effort):
    params = MiniMaxDeployModelParameters(
        name="team-chat",
        backend="MiniMax-M4",
        api_key="test-key",
        reasoning_effort=effort,
    )
    assert params.context_length == 1_000_000
    client = MiniMaxLLMClient.new_client(params)
    payload = client._build_request(
        ModelRequest(model=client.default_model, messages=[])
    )
    assert payload["model"] == "MiniMax-M4"
    if effort is None:
        assert "reasoning_effort" not in payload
    else:
        assert payload["reasoning_effort"] == effort


@pytest.mark.parametrize(
    "model,effort", [("MiniMax-M4", "none"), ("MiniMax-M3", "high")]
)
def test_invalid_deployment_effort_is_rejected_before_opening_a_client(model, effort):
    params = MiniMaxDeployModelParameters(name=model, reasoning_effort=effort)
    with pytest.raises(ValueError, match="Unsupported MiniMax reasoning effort"):
        MiniMaxLLMClient.new_client(params)


@pytest.mark.asyncio
async def test_legacy_context_default():
    client = MiniMaxLLMClient(api_key="test-key")
    (metadata,) = await client.models()
    assert metadata.model == "MiniMax-M3"
    assert metadata.context_length == 204800


@pytest.mark.parametrize(
    "provider,model,replay",
    [
        (MiniMaxLLMClient, "MiniMax-M4", True),
        (MiniMaxLLMClient, "MiniMax-M3", False),
        (OpenAILLMClient, "MiniMax-M4", False),
    ],
)
def test_tool_reasoning_is_forwarded_only_by_the_m4_provider(
    provider, model, replay, caplog
):
    reasoning = "Synthetic private reasoning."
    history = ModelMessage.from_openai_messages(
        [
            {
                "role": "assistant",
                "content": None,
                "reasoning_content": reasoning,
                "tool_calls": [
                    {
                        "type": "function",
                        "id": "call-1",
                        "function": {"name": "lookup", "arguments": "{}"},
                    }
                ],
            },
            {"role": "tool", "tool_call_id": "call-1", "content": "cobalt"},
        ]
    )
    request = ModelRequest(model=model, messages=history)
    client = provider(model=model, api_key="test-key")
    with caplog.at_level("INFO"):
        messages = client._request_messages(request, client._build_request(request))
    assert ("reasoning_content" in messages[0]) == replay
    if replay:
        assert messages[0]["reasoning_content"] == reasoning
    assert messages[1]["tool_call_id"] == "call-1"
    assert reasoning not in str(request.to_trace_metadata())
    assert reasoning not in caplog.text


def test_m4_deployment_keeps_an_explicit_window_and_legacy_defaults():
    params = MiniMaxDeployModelParameters(
        name="team-chat", backend="MiniMax-M4", context_length=64_000
    )
    assert params.context_length == 64_000
    assert MiniMaxDeployModelParameters(name="MiniMax-M3").context_length is None
