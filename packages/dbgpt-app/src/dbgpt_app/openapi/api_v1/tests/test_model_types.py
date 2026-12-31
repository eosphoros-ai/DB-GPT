from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from dbgpt.model.base import ModelInstance
from dbgpt.model.cluster.storage import ModelProviderConfigItem
from dbgpt_app.openapi.api_v1 import api_v1
from dbgpt_serve.model.api import endpoints


@pytest.mark.asyncio
async def test_model_types_distinguishes_providers_and_deduplicates_replicas(
    monkeypatch,
):
    controller = AsyncMock()
    controller.get_all_instances.return_value = [
        ModelInstance(f"{name}@llm", "localhost", port)
        for port, name in enumerate(
            [
                "proxy/xm4/org/shared",
                "proxy/xm4/org/shared",
                "custom/one/org/shared",
                "proxy/openai/codegpt_proxyllm",
                "legacy-name",
            ]
        )
    ] + [ModelInstance("embedding@text2vec", "localhost", 8000)]
    store = Mock()
    store.list_all.return_value = [
        ModelProviderConfigItem(
            provider="custom/one", label="内部网关", api_key="secret"
        )
    ]
    monkeypatch.setattr(endpoints, "get_provider_config_storage", lambda: store)
    app = FastAPI()
    app.include_router(api_v1.router, prefix="/api")
    app.dependency_overrides[api_v1.get_model_controller] = lambda: controller
    async with AsyncClient(
        transport=ASGITransport(app), base_url="http://test"
    ) as client:
        response = await client.get("/api/v1/model/types")
        assert response.json()["data"] == [
            "custom/one/org/shared",
            "legacy-name",
            "proxy/xm4/org/shared",
        ]
        store.list_all.assert_not_called()
        details = await client.get("/api/v1/model/types?details=true")
        assert "secret" not in details.text
        assert details.json()["data"] == [
            {
                "id": "custom/one/org/shared",
                "model": "org/shared",
                "provider": "custom/one",
                "provider_name": "内部网关",
            },
            {
                "id": "legacy-name",
                "model": "legacy-name",
                "provider": None,
                "provider_name": None,
            },
            {
                "id": "proxy/xm4/org/shared",
                "model": "org/shared",
                "provider": "proxy/xm4",
                "provider_name": "XM4",
            },
        ]
        store.list_all.assert_called_once()
