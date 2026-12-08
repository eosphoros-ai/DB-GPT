from unittest.mock import MagicMock

import pytest

from dbgpt.model.proxy import InferenceNetLLMClient as LazyInferenceNetLLMClient
from dbgpt.model.proxy.llms.inferencenet import (
    INFERENCE_NET_API_BASE,
    InferenceNetDeployModelParameters,
    InferenceNetLLMClient,
)
from dbgpt.model.utils.provider_test import _build_test_request


def test_lazy_export():
    assert LazyInferenceNetLLMClient is InferenceNetLLMClient


def test_probe_uses_default_url():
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


def test_env_var_fallback_and_context_length(monkeypatch):
    monkeypatch.setenv("INFERENCE_API_KEY", "env-key")
    monkeypatch.delenv("INFERENCE_API_BASE", raising=False)

    client = InferenceNetLLMClient(
        model="kimi-k3.1-pro-cyber",
        openai_client=MagicMock(),
    )
    assert client.default_model == "kimi-k3.1-pro-cyber"
    assert client.context_length == 1_048_576

    schematron = InferenceNetLLMClient(
        model="inference-net/schematron-v2-turbo",
        openai_client=MagicMock(),
    )
    assert schematron.context_length == 128_000


def test_deploy_parameters_defaults():
    params = InferenceNetDeployModelParameters(name="deepseek-v4.1-flash-1017")
    assert params.provider == "proxy/inferencenet"
    assert params.api_base == "${env:INFERENCE_API_BASE:-https://api.inference.net/v1}"
    assert params.api_key == "${env:INFERENCE_API_KEY}"
