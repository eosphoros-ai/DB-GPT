"""Tests for streaming usage reporting in the OpenAI-compatible proxy client."""

from dbgpt.core import ModelMessage, ModelRequest
from dbgpt.model.proxy.llms.chatgpt import OpenAILLMClient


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


def test_stream_options_can_be_overridden_by_openai_kwargs():
    client = _client({"stream_options": {"include_usage": False}})
    payload = client._build_request(_request(), stream=True)
    assert payload["stream_options"] == {"include_usage": False}
