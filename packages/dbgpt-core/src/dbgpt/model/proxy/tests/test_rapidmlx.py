"""Tests for the Rapid-MLX proxy LLM client."""

from dbgpt.model.proxy import RapidMLXLLMClient
from dbgpt.model.proxy.llms.rapidmlx import RapidMLXDeployModelParameters


def test_rapidmlx_keyless_defaults(monkeypatch):
    monkeypatch.delenv("RAPIDMLX_API_KEY", raising=False)
    monkeypatch.delenv("RAPIDMLX_API_BASE", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    model = "mlx-community/Qwen3.5-4B-MLX-4bit"
    params = RapidMLXDeployModelParameters(name=model)
    assert params.provider == "proxy/rapidmlx"
    assert params.api_base == "${env:RAPIDMLX_API_BASE:-http://localhost:8000/v1}"
    assert params.api_key == "${env:RAPIDMLX_API_KEY:-}"

    client = RapidMLXLLMClient.new_client(params)
    assert client.client.api_key == "EMPTY"
    assert str(client.client.base_url).rstrip("/") == "http://localhost:8000/v1"
    assert client.default_model == model
    assert client.context_length == 32 * 1024
