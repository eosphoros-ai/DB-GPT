import json
from unittest.mock import AsyncMock, Mock

import pytest

from dbgpt.core import InMemoryStorage
from dbgpt.model.base import ModelInstance
from dbgpt.model.cluster.base import WorkerStartupRequest
from dbgpt.model.cluster.client import DefaultLLMClient
from dbgpt.model.cluster.storage import ModelProviderConfigStorage, ModelStorage
from dbgpt.model.cluster.worker.manager import LocalWorkerManager
from dbgpt.model.proxy.llms.chatgpt import OpenAICompatibleDeployModelParameters
from dbgpt.storage.metadata import DatabaseManager
from dbgpt.storage.metadata.db_storage import SQLAlchemyStorage
from dbgpt.util.serialization.json_serialization import JsonSerializer
from dbgpt_serve.model.api.endpoints import (
    create_custom_provider,
    disable_provider_model,
    disconnect_provider,
    model_list,
    model_stop,
    start_model,
)
from dbgpt_serve.model.api.schemas import (
    ProviderCustomRequest,
    ProviderModelRequest,
    ProviderRequest,
)
from dbgpt_serve.model.models.model_adapter import (
    ModelStorageAdapter,
    restore_custom_provider_ids,
)
from dbgpt_serve.model.models.models import ModelProviderConfigEntity, ServeEntity


def test_legacy_custom_gateways_are_restored_only_for_unique_matches(tmp_path):
    db = DatabaseManager()
    db.init_db(f"sqlite:///{tmp_path}/legacy.db")
    ServeEntity.__table__.create(db.engine)
    ModelProviderConfigEntity.__table__.create(db.engine)
    credentials = {"api_key": "test-key", "api_base": "https://one.example/v1"}
    with db.session() as session:
        for provider, models in [
            ("custom/one", ["recover", "ambiguous", "manual", "openai"]),
            ("custom/two", ["ambiguous"]),
            ("proxy/openai", ["openai"]),
        ]:
            session.add(
                ModelProviderConfigEntity(
                    provider=provider, enabled_models=json.dumps(models), **credentials
                )
            )
        for name in ("recover", "ambiguous", "unrelated", "manual", "openai"):
            params = {"name": name, "provider": "proxy/openai", **credentials}
            if name == "manual":
                params["concurrency"] = 3
            session.add(
                ServeEntity(
                    host="localhost",
                    port=8000,
                    model=name,
                    provider="proxy/openai",
                    worker_type="llm",
                    params=json.dumps(params),
                )
            )
    for _ in range(2):
        with db.session() as session:
            restore_custom_provider_ids(session)
    with db.session() as session:
        rows = {row.model: row for row in session.query(ServeEntity)}
        assert rows["recover"].provider == "custom/one"
        assert json.loads(rows["recover"].params)["provider"] == "custom/one"
        for name in ("ambiguous", "unrelated", "manual", "openai"):
            assert rows[name].provider == "proxy/openai"
    db.engine.dispose()


@pytest.fixture(params=["memory", "database"])
def model_storage(request, tmp_path):
    if request.param == "memory":
        yield ModelStorage(InMemoryStorage(JsonSerializer()))
        return
    db = DatabaseManager()
    db.init_db(f"sqlite:///{tmp_path}/models.db")
    ServeEntity.__table__.create(db.engine)
    yield ModelStorage(
        SQLAlchemyStorage(db, ServeEntity, ModelStorageAdapter(), JsonSerializer())
    )
    db.engine.dispose()


@pytest.mark.asyncio
async def test_custom_gateways_can_share_a_model_across_restarts(
    model_storage, monkeypatch
):
    monkeypatch.setattr(
        "dbgpt.model.utils.provider_test.test_provider_connection",
        AsyncMock(return_value=(True, "")),
    )
    providers = ModelProviderConfigStorage(InMemoryStorage(JsonSerializer()))

    def make_manager():
        manager = LocalWorkerManager(
            host="localhost", port=8000, model_storage=model_storage
        )
        monkeypatch.setattr(manager, "_build_worker", lambda **kwargs: Mock())
        return manager

    manager = make_manager()
    for label in ("One", "Two"):
        result = await create_custom_provider(
            ProviderCustomRequest(
                label=label,
                api_base=f"https://{label.lower()}.example/v1",
                api_key="test-key",
                models=["org/shared"],
            ),
            providers,
            manager,
        )
        assert result.data["enabled_models"] == ["org/shared"]
    ids = ["custom/one/org/shared", "custom/two/org/shared"]
    assert await DefaultLLMClient(manager).list_model_names() == ids
    assert len(model_storage.all_models()) == 2
    assert len(model_storage.query_models(ids[1], "llm")) == 1

    controller = AsyncMock()
    controller.get_all_instances.side_effect = [
        [ModelInstance("WorkerManager@service", "localhost", 8000)],
        [ModelInstance(f"{name}@llm", "localhost", 8000) for name in ids],
    ]
    monkeypatch.setattr(
        "dbgpt_serve.model.api.endpoints.get_provider_config_storage",
        lambda: providers,
    )
    models = (await model_list(controller)).data
    assert [(m.model_name, m.provider, m.provider_name, m.model) for m in models] == [
        (ids[0], "custom/one", "One", "org/shared"),
        (ids[1], "custom/two", "Two", "org/shared"),
    ]
    request = WorkerStartupRequest(
        host="localhost",
        port=8000,
        model=models[1].model_name,
        worker_type="llm",
        params={},
    )
    assert (await model_stop(request, manager)).success
    assert await DefaultLLMClient(manager).list_model_names() == [ids[0]]
    assert (await start_model(request, manager, model_storage)).success
    assert await DefaultLLMClient(manager).list_model_names() == ids

    await manager.stop()
    manager = make_manager()
    await manager.start()
    client = DefaultLLMClient(manager)
    assert await client.list_model_names() == ids
    instance = await manager.select_one_instance("llm", ids[1])
    assert isinstance(instance.model_params, OpenAICompatibleDeployModelParameters)
    assert instance.model_params.provider == "proxy/openai"
    assert instance.model_params.api_base == "https://two.example/v1"
    await disable_provider_model(
        ProviderModelRequest(provider="custom/one", model="org/shared"),
        providers,
        manager,
    )
    assert await client.list_model_names() == [ids[1]]
    assert [req.params["provider"] for req in model_storage.all_models()] == [
        "custom/two"
    ]
    await disconnect_provider(
        ProviderRequest(provider="custom/two"), providers, manager
    )
    assert not await client.list_model_names()
    assert not model_storage.all_models()
