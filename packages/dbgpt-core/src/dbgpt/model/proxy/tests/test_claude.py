"""Tests for the Claude proxy LLM client."""

from importlib.util import find_spec
from unittest.mock import patch

import pytest

from dbgpt.core import ModelRequest
from dbgpt.model.proxy.llms.claude import ClaudeLLMClient

pytestmark = pytest.mark.skipif(
    find_spec("anthropic") is None, reason="requires the optional Anthropic SDK"
)


@pytest.fixture
def client():
    return ClaudeLLMClient(api_key="test-key")


def test_constructor_sets_api_base_from_argument_or_default(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    assert ClaudeLLMClient(api_key="k")._api_base == "https://api.anthropic.com"
    custom = ClaudeLLMClient(api_key="k", api_base="https://claude.example.com")
    assert custom._api_base == "https://claude.example.com"


def test_client_builds_without_proxy():
    plain = ClaudeLLMClient(api_key="k").client
    assert plain.api_key == "k"


def test_client_configures_proxy_transport():
    import anthropic

    proxy_url = "http://127.0.0.1:8080"
    with patch.object(
        anthropic, "DefaultAsyncHttpxClient", wraps=anthropic.DefaultAsyncHttpxClient
    ) as transport:
        ClaudeLLMClient(api_key="k", proxies=proxy_url).client
    transport.assert_called_once_with(proxy=proxy_url)


def test_client_rejects_proxy_mappings():
    with pytest.raises(ValueError, match="single proxy URL"):
        ClaudeLLMClient(
            api_key="k",
            proxies={
                "http://": "http://127.0.0.1:8080",
                "https://": "http://127.0.0.1:8081",
            },
        ).client


@pytest.mark.parametrize("stop, expected", [("END", ["END"]), (["a", "b"], ["a", "b"])])
def test_build_request_maps_stop_to_stop_sequences(client, stop, expected):
    request = ModelRequest(model="claude-3-5-sonnet-20241022", messages=[], stop=stop)
    payload = client._build_request(request)
    assert payload["stop_sequences"] == expected
    assert "stop" not in payload
