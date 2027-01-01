import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from dbgpt.agent import LLMConfig
from dbgpt.agent.core.memory.llm import BaseLLMCaller
from dbgpt.agent.expand.tool_calling_agent import ToolCallingReActAgent
from dbgpt.agent.util.llm.llm import LLMStrategyType
from dbgpt.agent.util.llm.strategy.priority import LLMStrategyPriority
from dbgpt.core import ModelMessage, ModelMetadata, ModelOutput, ModelRequest
from dbgpt.model.cluster.client import DefaultLLMClient
from dbgpt.model.cluster.manager_base import WorkerManager


@pytest.fixture
def manager():
    manager = AsyncMock(spec=WorkerManager)
    instances = [
        SimpleNamespace(worker_key=f"{name}@llm", stopped=False)
        for name in ("qwen-plus", "DeepSeek-V3", "qwen-plus")
    ]
    manager.get_all_model_instances.return_value = instances
    manager.get_model_instances.side_effect = lambda worker_type, name, healthy_only: [
        instance
        for instance in instances
        if instance.worker_key == f"{name}@{worker_type}"
    ]

    def metadata(params):
        if params["model"] == "DeepSeek-V3":
            raise RuntimeError("DeepSeek metadata unavailable")
        return ModelMetadata(model=params["model"], context_length=8192)

    manager.get_model_metadata.side_effect = metadata
    return manager


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "priority,excluded,expected",
    [
        ([], [], "DeepSeek-V3"),
        (["qwen-plus", "DeepSeek-V3"], [], "qwen-plus"),
        (["qwen-plus", "DeepSeek-V3"], ["qwen-plus"], "DeepSeek-V3"),
        (["removed"], ["DeepSeek-V3"], "qwen-plus"),
    ],
)
async def test_agent_selects_from_registered_names(
    manager, priority, excluded, expected
):
    client = DefaultLLMClient(manager)
    config = LLMConfig(llm_client=client)
    if priority:
        config.llm_strategy = LLMStrategyType.Priority
        config.strategy_context = json.dumps(priority)
    agent = ToolCallingReActAgent().bind(config)

    assert await agent._a_select_llm_model(excluded) == expected
    manager.get_all_model_instances.assert_awaited_once_with("llm", healthy_only=True)
    manager.get_model_metadata.assert_not_awaited()


@pytest.mark.asyncio
async def test_agent_priority_resolves_old_names_without_switching_providers(manager):
    client = DefaultLLMClient(manager)
    first = SimpleNamespace(worker_key="proxy/xm4/shared@llm", stopped=False)
    second = SimpleNamespace(worker_key="custom/other/shared@llm", stopped=False)
    instances = manager.get_all_model_instances.return_value
    instances.append(first)

    async def select(name):
        config = LLMConfig(
            llm_client=client,
            llm_strategy=LLMStrategyType.Priority,
            strategy_context=json.dumps([name]),
        )
        return await ToolCallingReActAgent().bind(config)._a_select_llm_model()

    assert await select("shared") == "proxy/xm4/shared"
    assert (
        await LLMStrategyPriority(client, '["shared"]').next_llm() == "proxy/xm4/shared"
    )
    instances.append(second)
    with pytest.raises(ValueError, match="Ambiguous"):
        await select("shared")
    assert await select("custom/other/shared") == "custom/other/shared"
    instances.remove(second)
    with pytest.raises(ValueError, match="custom/other/shared"):
        await select("custom/other/shared")


@pytest.mark.asyncio
async def test_generation_reads_only_the_target_workers_metadata(manager):
    client = DefaultLLMClient(manager)
    request = ModelRequest.build_request(
        "qwen-plus", [ModelMessage(role="human", content="Hello")]
    )
    manager.generate.return_value = ModelOutput.build("hello")
    assert (await client.generate(request)).text == "hello"
    assert (await client.get_model_metadata("qwen-plus")).context_length == 8192
    manager.get_all_model_instances.assert_not_awaited()
    manager.get_model_metadata.assert_awaited_once_with({"model": "qwen-plus"})
    assert manager.generate.await_args.args[0]["model"] == "qwen-plus"

    with pytest.raises(RuntimeError, match="DeepSeek metadata unavailable"):
        await client.get_model_metadata("DeepSeek-V3")
    with pytest.raises(ValueError, match="Model removed not found"):
        await client.get_model_metadata("removed")


@pytest.mark.asyncio
async def test_memory_caller_reselects_after_initial_metadata_failure(manager):
    client = DefaultLLMClient(manager)
    caller = BaseLLMCaller()
    with pytest.raises(RuntimeError, match="DeepSeek metadata unavailable"):
        await caller.call_llm("Hello", client)

    instances = manager.get_all_model_instances.return_value
    instances[:] = [i for i in instances if i.worker_key != "DeepSeek-V3@llm"]
    manager.generate.side_effect = lambda params: ModelOutput.build(params["model"])

    assert await caller.call_llm("Hello", client) == "qwen-plus"
    assert caller.model == "qwen-plus"


@pytest.mark.asyncio
async def test_memory_caller_preserves_explicit_model_after_metadata_failure(manager):
    caller = BaseLLMCaller(model="DeepSeek-V3")
    with pytest.raises(RuntimeError, match="DeepSeek metadata unavailable"):
        await caller.call_llm("Hello", DefaultLLMClient(manager))

    assert caller.model == "DeepSeek-V3"
    manager.get_all_model_instances.assert_not_awaited()


@pytest.mark.asyncio
async def test_priority_strategy_uses_registered_names(manager):
    client = DefaultLLMClient(manager)
    strategy = LLMStrategyPriority(client, json.dumps(["qwen-plus", "DeepSeek-V3"]))
    assert await strategy.next_llm(excluded_models=["DeepSeek-V3"]) == "qwen-plus"
    manager.get_model_metadata.assert_not_awaited()


@pytest.mark.asyncio
async def test_detailed_catalog_keeps_full_metadata_and_stable_order(manager):
    client = DefaultLLMClient(manager)
    with pytest.raises(RuntimeError, match="DeepSeek metadata unavailable"):
        await client.models()

    manager.get_model_metadata.side_effect = lambda params: ModelMetadata(
        model=params["model"], context_length=32768
    )
    assert [(m.model, m.context_length) for m in await client.models()] == [
        ("DeepSeek-V3", 32768),
        ("qwen-plus", 32768),
    ]

    catalog = await client.cached_models()
    manager.get_model_metadata.reset_mock()
    assert await client.get_model_metadata("qwen-plus") is catalog[1]
    manager.get_model_metadata.assert_not_awaited()
