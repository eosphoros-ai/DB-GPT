import asyncio
from dataclasses import replace
from unittest.mock import AsyncMock, Mock

import pytest

from dbgpt.model.cluster.base import WorkerStartupRequest
from dbgpt.model.cluster.client import DefaultLLMClient
from dbgpt.model.cluster.tests.conftest import _create_workers, _new_worker_params
from dbgpt.model.cluster.worker.manager import LocalWorkerManager
from dbgpt.model.model_id import configured_provider_key, provider_display_info
from dbgpt.model.parameter import ModelsDeployParameters, ModelWorkerParameters
from dbgpt.model.proxy.llms.chatgpt import OpenAICompatibleDeployModelParameters
from dbgpt.util.configure import ConfigurationManager


def _config(*urls, **extra):
    return ConfigurationManager(
        {
            "llms": [
                dict(
                    provider="proxy/openai",
                    name="org/shared",
                    api_base=url,
                    api_key="test-key",
                    **extra,
                )
                for url in urls
            ]
        }
    ).parse_config(ModelsDeployParameters)


@pytest.mark.asyncio
async def test_openai_gateways_route_to_their_own_endpoint():
    cfg = _config("https://one.example/v1", "https://two.example/v1")
    manager = LocalWorkerManager()
    for params, (worker, _, _) in zip(cfg.llms, _create_workers(2)):
        worker.generate = lambda data, p=params: (p.api_base, data["model"])
        assert manager.add_worker(worker, _new_worker_params(), params)
    ids = await DefaultLLMClient(manager).list_model_names()
    assert len(ids) == 2 and cfg.default_llm in ids
    for name in ("org/shared", "proxy/openai/org/shared"):
        with pytest.raises(ValueError, match="Ambiguous"):
            await manager.get_model_instances("llm", name)
    assert await manager.generate({"model": cfg.default_llm}) == (
        "https://one.example/v1",
        "org/shared",
    )
    other = next(i for i in ids if i != cfg.default_llm)
    assert await manager.generate({"model": other}) == (
        "https://two.example/v1",
        "org/shared",
    )


def test_stable_ids_and_advanced_override():
    config = _config("https://ONE.example:443/v1/", provider_name="AntChat")
    params = config.llms[0]
    assert params.provider_name == "AntChat"
    assert "provider_id" not in {
        d.param_name
        for d in OpenAICompatibleDeployModelParameters.get_parameter_descriptions()
    }

    key = configured_provider_key

    updated = replace(
        params,
        provider_name="New label",
        api_key="new-key",
        api_base="https://one.example/v1",
    )
    assert key(params) == key(updated)
    assert key(params) != key(replace(params, api_base="https://two.example/v1"))
    explicit = replace(params, provider_id="stable")
    assert key(explicit) == key(replace(explicit, api_base="https://two.example/v1"))
    assert key(explicit) != key(replace(explicit, provider_id="account-2"))
    with pytest.raises(ValueError, match="provider_id"):
        _config("https://one.example/v1", "https://two.example/v1", provider_id="same")
    with pytest.raises(ValueError, match="provider_id"):
        _config("https://one.example/v1", provider_id="invalid/id")


def test_registry_only_receives_display_metadata():
    params = _config(
        "https://user:password@ONE.example:443/private?key=secret",
        provider_name=" AntChat ",
    ).llms[0]
    assert provider_display_info(params) == {"host": "one.example", "name": "AntChat"}
    assert configured_provider_key(params) == configured_provider_key(
        replace(params, api_base="https://one.example/private/")
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("worker_type", [None, "llm"])
async def test_restart_configured_gateway_preserves_route_without_storing_keys(
    monkeypatch,
    worker_type,
):
    config = _config("https://one.example/v1", "https://two.example/v1")
    storage = Mock()
    manager = LocalWorkerManager(model_storage=storage)
    for params, (worker, _, _) in zip(config.llms, _create_workers(2)):
        manager.add_worker(
            worker, ModelWorkerParameters(worker_type=worker_type), params
        )
    request = WorkerStartupRequest(
        host="", port=0, worker_type="llm", model=config.default_llm, params={}
    )
    await manager.model_shutdown(request)
    assert not await manager.get_model_instances("llm", config.default_llm)
    other = await manager.select_one_instance("llm", "proxy/openai/org/shared")
    assert other.model_params.api_base == "https://two.example/v1"
    monkeypatch.setattr(manager, "_build_worker", lambda **kwargs: Mock())
    await manager.model_startup(request)
    restarted = await manager.select_one_instance("llm", config.default_llm)
    assert restarted.model_params.api_base == "https://one.example/v1"
    storage.save_or_update.assert_not_called()


@pytest.mark.asyncio
async def test_late_heartbeat_cannot_reactivate_stopped_gateway():
    started, release = asyncio.Event(), asyncio.Event()
    events = []

    async def heartbeat(data):
        started.set()
        await release.wait()
        events.append("heartbeat")

    async def deregister(data):
        events.append("deregister")

    manager = LocalWorkerManager(
        register_func=AsyncMock(),
        deregister_func=deregister,
        send_heartbeat_func=heartbeat,
    )
    params = _config("https://one.example/v1").llms[0]
    manager.add_worker(_create_workers(1)[0][0], _new_worker_params(), params)
    await manager._start_all_worker(None)
    await asyncio.wait_for(started.wait(), timeout=2)
    instance = await manager.select_one_instance("llm", params.name)
    request = WorkerStartupRequest(
        host="", port=0, worker_type="llm", model=params.name, params={}
    )
    stopping = asyncio.create_task(manager.model_shutdown(request))
    await asyncio.wait_for(instance.stop_event.wait(), timeout=2)
    release.set()
    await asyncio.wait_for(stopping, timeout=2)
    assert events == ["heartbeat", "deregister"]
