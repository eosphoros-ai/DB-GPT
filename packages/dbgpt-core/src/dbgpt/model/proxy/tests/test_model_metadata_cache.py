from unittest.mock import AsyncMock

import pytest
from cachetools import TTLCache

from dbgpt.core import ModelMetadata
from dbgpt.model.proxy.llms.ollama import OllamaLLMClient


@pytest.mark.asyncio
async def test_proxy_clients_have_independent_model_catalogs():
    qwen = OllamaLLMClient(model="qwen-plus", model_alias="shared", context_length=8192)
    deepseek = OllamaLLMClient(
        model="DeepSeek-V3", model_alias="shared", context_length=32768
    )

    assert (await qwen.get_model_metadata(qwen.default_model)).model == "qwen-plus"
    assert (await deepseek.get_model_metadata("DeepSeek-V3")).context_length == 32768
    assert (await qwen.get_model_metadata("shared")).context_length == 8192
    assert (await deepseek.get_model_metadata("shared")).context_length == 32768
    with pytest.raises(ValueError, match="Model DeepSeek-V3 not found"):
        await qwen.get_model_metadata("DeepSeek-V3")


@pytest.mark.asyncio
async def test_catalog_and_name_index_refresh_together(monkeypatch):
    now = 0
    cache = TTLCache(maxsize=100, ttl=60, timer=lambda: now)
    monkeypatch.setattr(OllamaLLMClient, "cache", cache)
    client = OllamaLLMClient()
    names = [f"model-{i}" for i in range(128)]
    catalog = [ModelMetadata(model=name) for name in names]
    replacement = ModelMetadata(model=["new-model", "alias"])
    load = AsyncMock(side_effect=[catalog, [replacement]])
    monkeypatch.setattr(client, "models", load)

    assert await client.list_model_names() == names
    assert await client.cached_models() == catalog
    assert await client.get_model_metadata("model-0") is catalog[0]
    assert await client.get_model_metadata("model-127") is catalog[-1]
    now = 59
    assert await client.list_model_names() == names
    load.assert_awaited_once_with()

    now = 60
    with pytest.raises(ValueError, match="Model model-0 not found"):
        await client.get_model_metadata("model-0")
    assert await client.list_model_names() == ["new-model", "alias"]
    assert await client.get_model_metadata("alias") is replacement
    assert await client.cached_models() == [replacement]
    assert load.await_count == 2
