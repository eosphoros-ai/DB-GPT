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


@pytest.mark.parametrize(
    "names,hosts,expected",
    [
        ([""], ["one.example"], [None]),
        (["AntChat", "Poolab"], ["one.example", "two.example"], ["AntChat", "Poolab"]),
        (
            ["Shared"] * 2,
            ["one.example", "two.example"],
            ["Shared (one.example)", "Shared (two.example)"],
        ),
        (["", ""], ["one.example", "two.example"], ["one.example", "two.example"]),
        (["", ""], ["one.example"] * 2, ["one.example 1", "one.example 2"]),
        (["", ""], ["", ""], ["Gateway 1", "Gateway 2"]),
    ],
)
@pytest.mark.asyncio
async def test_gateway_labels_in_both_lists(names, hosts, expected):
    workers = [
        ModelInstance(
            f"proxy/openai~gw{i}/org/shared@llm",
            "localhost",
            8000,
            healthy=True,
            provider_info={"name": name, "host": host},
        )
        for i, (name, host) in enumerate(zip(names, hosts))
    ]
    controller = AsyncMock()
    controller.get_all_instances.side_effect = [workers + workers, [], workers]
    details = (await api_v1.model_types(controller, details=True)).data
    assert [item["provider_name"] for item in details] == expected
    assert all(item["provider"] == "proxy/openai" for item in details)
    cards = (await endpoints.model_list(controller)).data
    assert [card.provider_name for card in cards] == expected
    assert [card.model_name for card in cards] == [item["id"] for item in details]


@pytest.mark.asyncio
async def test_offline_instances_do_not_change_live_gateway_labels():
    live = ModelInstance(
        "proxy/openai~new/org/shared@llm",
        "localhost",
        8000,
        healthy=True,
        provider_info={"host": "live.example"},
    )
    offline = ModelInstance(
        "proxy/openai~old/org/shared@llm",
        "localhost",
        8001,
        healthy=False,
        provider_info={"host": "old.example"},
    )
    controller = AsyncMock()
    controller.get_all_instances.side_effect = [[live], [], [live, offline]]
    details = (await api_v1.model_types(controller, details=True)).data
    cards = (await endpoints.model_list(controller)).data
    assert len(cards) == 2
    assert cards[0].provider_name == details[0]["provider_name"] is None
    assert cards[1].model == "org/shared"
    assert not cards[1].healthy


def test_offline_replica_cannot_override_a_live_gateway():
    model_id = "proxy/openai~one/org/shared"
    live = ModelInstance(f"{model_id}@llm", "localhost", 8000, healthy=True)
    stale = ModelInstance(
        f"{model_id}@llm",
        "localhost",
        8001,
        healthy=False,
        provider_info={"name": "Old name"},
    )
    for replicas in ([live, stale], [stale, live]):
        assert (
            endpoints.describe_llms([model_id], replicas)[model_id]["provider_name"]
            is None
        )
