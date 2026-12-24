"""Tests for MartLLM proxy LLM client."""

import os
from unittest.mock import MagicMock, patch

import pytest

from dbgpt.model.proxy.llms.martllm import (
    _MARTLLM_DEFAULT_MODEL,
    MartLLMClient,
    MartLLMDeployModelParameters,
)


@pytest.fixture
def sdk_builder():
    """Replace the SDK client builder, so no HTTP client is built and no
    proxy or Azure settings are read from the process environment."""
    with patch(
        "dbgpt.model.utils.chatgpt_utils._build_openai_client",
        return_value=("open_ai", MagicMock()),
    ) as builder:
        yield builder


class TestMartLLMNewClient:
    """``new_client`` is the path the TOML deployment takes."""

    def test_deploy_params_provider(self):
        assert MartLLMDeployModelParameters.provider == "proxy/martllm"

    @patch.dict(os.environ, {"MARTLLM_API_KEY": "test-key"}, clear=True)
    def test_unset_context_length_keeps_the_128k_default(self, sdk_builder):
        params = MartLLMDeployModelParameters(
            name=_MARTLLM_DEFAULT_MODEL, api_key="test-key"
        )
        assert params.context_length is None
        client = MartLLMClient.new_client(params)
        assert client._context_length == 128 * 1024
        assert client._context_length_source == "provider_default"
        assert client.default_model == _MARTLLM_DEFAULT_MODEL
        sdk_builder.assert_called_once()

    @patch.dict(os.environ, {"MARTLLM_API_KEY": "test-key"}, clear=True)
    def test_configured_context_length_is_passed_through(self, sdk_builder):
        # Below the 8192 fallback the parent applies when the window is unset.
        params = MartLLMDeployModelParameters(
            name="deepseek/deepseek-v4-pro", api_key="test-key", context_length=4096
        )
        client = MartLLMClient.new_client(params)
        assert client._context_length == 4096
        assert client._context_length_source == "adapter_metadata"
        assert client.default_model == "deepseek/deepseek-v4-pro"

    @patch.dict(
        os.environ,
        {"MARTLLM_API_KEY": "test-key", "OPENAI_API_TYPE": "azure"},
        clear=True,
    )
    def test_ignores_azure_api_type_from_the_environment(self, sdk_builder):
        params = MartLLMDeployModelParameters(
            name=_MARTLLM_DEFAULT_MODEL, api_key="test-key"
        )
        MartLLMClient.new_client(params)
        init_params = sdk_builder.call_args.kwargs["init_params"]
        assert init_params.api_type == "open_ai"
        assert init_params.api_base == "https://api.martllm.com/v1"

    @patch.dict(
        os.environ,
        {
            "MARTLLM_API_KEY": "test-key",
            "MARTLLM_API_BASE": "",
            "OPENAI_API_BASE": "https://other-gateway.example/v1",
        },
        clear=True,
    )
    def test_empty_base_env_keeps_martllm_base(self, sdk_builder):
        # The deploy default is the "${env:MARTLLM_API_BASE:-...}" template; an
        # empty variable resolves it to "", which must not reach the SDK builder
        # (it would fall back to OPENAI_API_BASE and send the MartLLM key there).
        params = MartLLMDeployModelParameters(name=_MARTLLM_DEFAULT_MODEL)
        MartLLMClient.new_client(params)
        init_params = sdk_builder.call_args.kwargs["init_params"]
        assert init_params.api_base == "https://api.martllm.com/v1"
        assert init_params.api_key == "test-key"

    @patch.dict(
        os.environ,
        {"MARTLLM_API_KEY": "", "OPENAI_API_KEY": "someone-elses-key"},
        clear=True,
    )
    def test_empty_key_env_raises_instead_of_using_openai_key(self, sdk_builder):
        params = MartLLMDeployModelParameters(name=_MARTLLM_DEFAULT_MODEL)
        with pytest.raises(ValueError, match="MARTLLM_API_KEY"):
            MartLLMClient.new_client(params)
        sdk_builder.assert_not_called()

    @patch.dict(os.environ, {"MARTLLM_API_KEY": "test-key"}, clear=True)
    def test_explicit_azure_api_type_is_overridden(self, sdk_builder):
        params = MartLLMDeployModelParameters(
            name=_MARTLLM_DEFAULT_MODEL, api_key="test-key", api_type="azure"
        )
        MartLLMClient.new_client(params)
        init_params = sdk_builder.call_args.kwargs["init_params"]
        assert init_params.api_type == "open_ai"


class TestMartLLMClientInit:
    """Direct construction, the programmatic path."""

    @patch.dict(os.environ, {}, clear=True)
    def test_alias_follows_the_model(self, sdk_builder):
        client = MartLLMClient(model="anthropic/claude-sonnet-4.6", api_key="k")
        assert client.default_model == "anthropic/claude-sonnet-4.6"
        assert client._model_alias == "anthropic/claude-sonnet-4.6"

    @patch.dict(os.environ, {}, clear=True)
    def test_explicit_alias_is_kept(self, sdk_builder):
        client = MartLLMClient(
            model="anthropic/claude-sonnet-4.6", model_alias="sonnet", api_key="k"
        )
        assert client._model_alias == "sonnet"
