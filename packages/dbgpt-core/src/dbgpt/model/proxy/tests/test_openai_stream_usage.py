"""Tests for streaming usage reporting in the OpenAI-compatible proxy client."""

from types import SimpleNamespace

import pytest

from dbgpt.core import ModelMessage, ModelRequest
from dbgpt.model.proxy.llms.chatgpt import (
    OpenAICompatibleDeployModelParameters,
    OpenAILLMClient,
)
from dbgpt.util.configure.manager import ConfigurationManager


def _client(openai_kwargs=None):
    client = OpenAILLMClient.__new__(OpenAILLMClient)
    client._openai_kwargs = openai_kwargs or {}
    client._model = "gpt-4o-mini"
    client._api_type = None
    return client


def _request():
    return ModelRequest(
        model="gpt-4o-mini",
        messages=[ModelMessage(role="user", content="hi")],
    )


def test_stream_options_set_on_streaming():
    client = _client()
    payload = client._build_request(_request(), stream=True)
    assert payload["stream"] is True
    assert payload["stream_options"] == {"include_usage": True}


def test_stream_options_absent_on_non_stream():
    client = _client()
    payload = client._build_request(_request())
    assert payload["stream"] is False
    assert "stream_options" not in payload


@pytest.mark.parametrize("value", [False, None])
def test_stream_options_omitted_when_disabled_via_openai_kwargs(value):
    client = _client({"stream_options": value})
    payload = client._build_request(_request(), stream=True)
    assert "stream_options" not in payload


def test_stream_options_explicit_value_preserved():
    client = _client({"stream_options": {"include_usage": False}})
    payload = client._build_request(_request(), stream=True)
    assert payload["stream_options"] == {"include_usage": False}


@pytest.mark.asyncio
async def test_generate_stream_v1_reports_trailing_usage_chunk():
    usage = {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15}

    def chunk(content=None, finish_reason=None):
        delta = SimpleNamespace(content=content)
        choice = SimpleNamespace(delta=delta, finish_reason=finish_reason)
        return SimpleNamespace(choices=[choice], usage=None)

    async def fake_stream():
        yield chunk("hello")
        yield chunk(None, finish_reason="stop")
        yield SimpleNamespace(
            choices=[],
            usage=SimpleNamespace(dict=lambda: usage),
        )

    client = _client()
    payload = client._build_request(_request(), stream=True)

    async def fake_create(messages, payload):
        assert payload["stream_options"] == {"include_usage": True}
        return fake_stream()

    client._create_chat_completion = fake_create
    outputs = [output async for output in client.generate_stream_v1([], payload)]

    assert outputs[-1].usage == usage


@pytest.mark.parametrize("value", [False, None])
def test_openai_kwargs_passthrough_from_config(value):
    params = ConfigurationManager(
        {
            "name": "gpt-4o-mini",
            "provider": "proxy/openai",
            "api_key": "sk-test",
            "api_base": "https://example.invalid/v1",
            "openai_kwargs": {"stream_options": value},
        }
    ).parse_config(OpenAICompatibleDeployModelParameters)
    assert params.openai_kwargs == {"stream_options": value}

    client = OpenAILLMClient.new_client(params)
    payload = client._build_request(_request(), stream=True)
    assert "stream_options" not in payload
