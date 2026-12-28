"""Exercise the OpenAI proxy through the SDK without a live provider."""

import json

import httpx
import pytest
from openai import AsyncAzureOpenAI, AsyncOpenAI

from dbgpt.core import ModelMessage, ModelRequest
from dbgpt.model.proxy.llms.chatgpt import OpenAILLMClient

_TOOL = {
    "type": "function",
    "function": {"name": "lookup", "parameters": {"type": "object"}},
}


@pytest.mark.asyncio
@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize(
    ("base_url", "configured", "requested", "expected"),
    [
        ("https://api.openai.com/v1", None, None, "gpt-6-luna"),
        ("https://api.openai.com/v1/", "gpt-4o", None, "gpt-4o"),
        ("https://api.openai.com/v1", None, "gpt-4o-mini", "gpt-4o-mini"),
        ("https://api.openai.com/v1", "gpt-6-luna", None, "gpt-6-luna"),
        ("https://gateway.example/v1", None, None, "gpt-4o-mini"),
        ("https://gateway.example/v1", None, "gpt-6-luna", "gpt-6-luna"),
        ("https://api.openai.com/other/v1", None, None, "gpt-4o-mini"),
    ],
)
async def test_openai_default_and_wire_parameters(
    base_url, configured, requested, expected, stream
):
    bodies = []

    def fake_api(request):
        assert request.url.path.endswith("/chat/completions")
        payload = json.loads(request.content)
        bodies.append(payload)
        if stream:
            chunk = {
                "id": "cmpl-test",
                "object": "chat.completion.chunk",
                "created": 1,
                "model": payload["model"],
                "choices": [
                    {
                        "delta": {"role": "assistant", "content": "ok"},
                        "index": 0,
                        "finish_reason": "stop",
                    }
                ],
            }
            return httpx.Response(
                200,
                text=f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n",
                headers={"content-type": "text/event-stream"},
            )
        return httpx.Response(
            200,
            json={
                "id": "cmpl-test",
                "object": "chat.completion",
                "created": 1,
                "model": payload["model"],
                "choices": [
                    {
                        "message": {"role": "assistant", "content": "ok"},
                        "index": 0,
                        "finish_reason": "stop",
                    }
                ],
                "usage": {
                    "prompt_tokens": 3,
                    "completion_tokens": 1,
                    "total_tokens": 4,
                },
            },
        )

    transport = httpx.MockTransport(fake_api)
    async with AsyncOpenAI(
        api_key="offline-test",
        base_url=base_url,
        http_client=httpx.AsyncClient(transport=transport),
    ) as sdk:
        proxy = OpenAILLMClient(model=configured, openai_client=sdk)
        call = ModelRequest(
            model=requested or "",
            messages=[ModelMessage(role="human", content="Look it up.")],
            max_new_tokens=512,
            temperature=0.4,
            top_p=0.8,
            tools=[_TOOL],
            tool_choice="required",
        )
        if stream:
            outputs = [part async for part in proxy.generate_stream(call)]
            result = outputs[-1]
        else:
            result = await proxy.generate(call)
        assert result.error_code == 0
        assert result.text == "ok"

    (sent,) = bodies
    assert sent["model"] == expected
    assert sent["stream"] is stream
    assert sent["tools"] == [_TOOL]
    assert sent["tool_choice"] == "required"
    if expected == "gpt-6-luna" and base_url.rstrip("/") == "https://api.openai.com/v1":
        assert sent["reasoning_effort"] == "none"
        assert sent["max_completion_tokens"] == 512
        assert not {"max_tokens", "temperature", "top_p"}.intersection(sent)
    else:
        assert sent["max_tokens"] == 512
        assert sent["temperature"] == 0.4
        assert sent["top_p"] == 0.8
        assert "reasoning_effort" not in sent


@pytest.mark.asyncio
async def test_azure_fallback_keeps_its_deployment_name():
    async with AsyncAzureOpenAI(
        api_key="offline-test",
        azure_endpoint="https://example.openai.azure.com",
        api_version="2024-10-21",
        http_client=httpx.AsyncClient(trust_env=False),
    ) as sdk:
        proxy = OpenAILLMClient(api_type="azure", openai_client=sdk)
        assert proxy.default_model == "gpt-35-turbo"
