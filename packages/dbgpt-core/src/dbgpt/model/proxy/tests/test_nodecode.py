"""Unit tests for the Nodecode proxy LLM provider."""

from pathlib import Path
from unittest.mock import patch

import pytest

from dbgpt.model.proxy.llms.nodecode import (
    NODECODE_HEADERS,
    NodecodeDeployModelParameters,
    NodecodeLLMClient,
    nodecode_generate_stream,
)


class _DummyOpenAIClient:
    """Minimal AsyncOpenAI stand-in that records with_options calls."""

    def __init__(self, custom_headers=None):
        self._custom_headers = dict(custom_headers or {})

    @property
    def default_headers(self):
        return dict(self._custom_headers)

    def with_options(self, *, default_headers=None):
        merged = dict(self._custom_headers)
        if default_headers:
            merged.update(default_headers)
        return _DummyOpenAIClient(custom_headers=merged)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for var in (
        "NODECODE_API_KEY",
        "NODECODE_API_BASE",
        "OPENAI_API_TYPE",
        "OPENAI_API_BASE",
        "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(var, raising=False)


class TestNodecodeClientInit:
    def test_requires_api_key(self):
        with pytest.raises(ValueError, match="NODECODE_API_KEY"):
            NodecodeLLMClient()

    def test_defaults_and_env_resolution(self, monkeypatch):
        monkeypatch.setenv("NODECODE_API_KEY", "sk-nc-env-key")
        dummy = _DummyOpenAIClient()
        with patch(
            "dbgpt.model.utils.chatgpt_utils._build_openai_client",
            return_value=("open_ai", dummy),
        ) as mock_build:
            client = NodecodeLLMClient()

        init_params = mock_build.call_args.kwargs["init_params"]
        assert init_params.api_key == "sk-nc-env-key"
        assert init_params.api_base == "https://api.nodecode.ai/v1"
        assert init_params.api_type == "open_ai"
        assert client.default_model == "nodecode-cyber-v1"
        assert client._context_length == 1_048_576
        for k, v in NODECODE_HEADERS.items():
            assert client.client.default_headers[k] == v

    def test_env_api_base_override(self, monkeypatch):
        monkeypatch.setenv("NODECODE_API_KEY", "sk-nc-env-key")
        monkeypatch.setenv("NODECODE_API_BASE", "https://custom.nodecode.ai/v1")
        dummy = _DummyOpenAIClient()
        with patch(
            "dbgpt.model.utils.chatgpt_utils._build_openai_client",
            return_value=("open_ai", dummy),
        ) as mock_build:
            NodecodeLLMClient()

        init_params = mock_build.call_args.kwargs["init_params"]
        assert init_params.api_base == "https://custom.nodecode.ai/v1"

    def test_env_template_resolution(self, monkeypatch):
        monkeypatch.setenv("NODECODE_API_KEY", "sk-nc-template-key")
        dummy = _DummyOpenAIClient()
        with patch(
            "dbgpt.model.utils.chatgpt_utils._build_openai_client",
            return_value=("open_ai", dummy),
        ) as mock_build:
            NodecodeLLMClient(
                api_key="${env:NODECODE_API_KEY}",
                api_base="${env:NODECODE_API_BASE:-https://api.nodecode.ai/v1}",
            )

        init_params = mock_build.call_args.kwargs["init_params"]
        assert init_params.api_key == "sk-nc-template-key"
        assert init_params.api_base == "https://api.nodecode.ai/v1"

    def test_ignores_ambient_azure_api_type(self, monkeypatch):
        monkeypatch.setenv("NODECODE_API_KEY", "sk-nc-env-key")
        monkeypatch.setenv("OPENAI_API_TYPE", "azure")
        dummy = _DummyOpenAIClient()
        with patch(
            "dbgpt.model.utils.chatgpt_utils._build_openai_client",
            return_value=("open_ai", dummy),
        ) as mock_build:
            NodecodeLLMClient()

        init_params = mock_build.call_args.kwargs["init_params"]
        assert init_params.api_type == "open_ai"

    @pytest.mark.asyncio
    async def test_model_alias_tracks_selected_model_and_preserves_explicit(self):
        dummy = _DummyOpenAIClient()
        client_default = NodecodeLLMClient(
            api_key="sk-nc-test",
            model="nodecode-decide-v1",
            openai_client=dummy,
        )
        assert [m.model for m in await client_default.models()] == [
            "nodecode-decide-v1"
        ]
        assert client_default._context_length == 32_768

        client_explicit = NodecodeLLMClient(
            api_key="sk-nc-test",
            model="nodecode-cyber-v1",
            model_alias="cyber-prod",
            openai_client=dummy,
        )
        assert [m.model for m in await client_explicit.models()] == ["cyber-prod"]

    def test_preserves_caller_attribution_headers(self):
        dummy = _DummyOpenAIClient(custom_headers={"X-Title": "Custom App"})
        client = NodecodeLLMClient(api_key="sk-nc-test", openai_client=dummy)
        assert client.client.default_headers["X-Title"] == "Custom App"
        assert (
            client.client.default_headers["HTTP-Referer"]
            == NODECODE_HEADERS["HTTP-Referer"]
        )


class TestNodecodeFactoryAndAdapter:
    def test_new_client_preserves_1m_context_and_proxy(self, monkeypatch):
        monkeypatch.setenv("NODECODE_API_KEY", "sk-nc-factory-key")
        params = NodecodeDeployModelParameters(
            name="nodecode-cyber-v1",
            http_proxy="http://127.0.0.1:8080",
        )
        dummy = _DummyOpenAIClient()
        with patch(
            "dbgpt.model.utils.chatgpt_utils._build_openai_client",
            return_value=("open_ai", dummy),
        ) as mock_build:
            client = NodecodeLLMClient.new_client(params)

        assert client._context_length == 1_048_576
        assert client.default_model == "nodecode-cyber-v1"
        init_params = mock_build.call_args.kwargs["init_params"]
        assert init_params.proxy == "http://127.0.0.1:8080"

    def test_new_client_honors_explicit_context_length(self):
        params = NodecodeDeployModelParameters(
            name="nodecode-cyber-v1",
            api_key="sk-nc-explicit",
            context_length=262_144,
        )
        dummy = _DummyOpenAIClient()
        with patch(
            "dbgpt.model.utils.chatgpt_utils._build_openai_client",
            return_value=("open_ai", dummy),
        ):
            client = NodecodeLLMClient.new_client(params)

        assert client._context_length == 262_144

    def test_adapter_registration_and_lazy_import(self):
        from dbgpt.model import scan_model_providers
        from dbgpt.model.adapter.base import get_model_adapter
        from dbgpt.model.proxy import NodecodeLLMClient as LazyNodecodeLLMClient

        assert LazyNodecodeLLMClient is NodecodeLLMClient
        scan_model_providers()
        adapter = get_model_adapter("proxy/nodecode", "nodecode-cyber-v1")
        assert adapter is not None
        assert adapter.model_param_class() is NodecodeDeployModelParameters
        assert (
            adapter.get_llm_client_class(
                NodecodeDeployModelParameters(name="nodecode-cyber-v1")
            )
            is NodecodeLLMClient
        )
        assert (
            adapter.get_async_generate_stream_function("nodecode-cyber-v1", "")
            is nodecode_generate_stream
        )

        models = adapter.supported_models()
        assert len(models) == 1
        meta = models[0]
        assert meta.model == ["nodecode-cyber-v1"]
        assert meta.context_length == 1_048_576
        assert meta.max_output_length == 131_072
        assert meta.function_calling is True
        assert meta.link == "https://nodecode.ai/docs/cyber"

    def test_provider_connection_probe_request(self):
        from dbgpt.model import scan_model_providers
        from dbgpt.model.utils.provider_test import _build_test_request

        scan_model_providers()
        url, headers = _build_test_request("proxy/nodecode", "sk-nc-test", None)
        assert url == "https://api.nodecode.ai/v1/models"
        assert headers["Authorization"] == "Bearer sk-nc-test"

    def test_example_toml_parses_cleanly(self):
        try:
            import tomllib
        except ImportError:
            import tomli as tomllib

        repo_root = Path(__file__).resolve().parents[7]
        toml_path = repo_root / "configs" / "dbgpt-proxy-nodecode.toml"
        if not toml_path.exists():
            pytest.skip("configs/ not present outside repository checkout")
        data = tomllib.loads(toml_path.read_text(encoding="utf-8"))
        llms = data["models"]["llms"]
        assert len(llms) == 1
        assert llms[0]["provider"] == "proxy/nodecode"
        assert llms[0]["name"] == "${env:LLM_MODEL_NAME:-nodecode-cyber-v1}"
        assert llms[0]["api_key"] == "${env:NODECODE_API_KEY}"
