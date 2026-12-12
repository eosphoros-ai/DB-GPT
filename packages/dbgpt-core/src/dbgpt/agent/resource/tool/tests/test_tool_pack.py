import pytest

from dbgpt.agent.resource.tool.base import tool
from dbgpt.agent.resource.tool.exceptions import (
    ToolExecutionException,
    ToolNotFoundException,
)
from dbgpt.agent.resource.tool.pack import ToolPack


@pytest.mark.asyncio
@pytest.mark.parametrize("execution", ["sync", "native_async", "thread"])
@pytest.mark.parametrize(
    "args, kwargs, expected",
    [
        ((1, 2), {"ignored": True}, 3),
        ((1,), {"second": 2, "ignored": True}, 3),
        ((), {"first": 1, "second": 2, "ignored": True}, 3),
        ((), {}, 30),
    ],
)
async def test_tool_pack_preserves_call_arguments(
    execution: str, args: tuple[int, ...], kwargs: dict[str, int | bool], expected: int
) -> None:
    received: list[tuple[int, int]] = []

    @tool
    def add(first: int = 10, second: int = 20) -> int:
        """Add two numbers."""
        received.append((first, second))
        return first + second

    @tool
    async def async_add(first: int = 10, second: int = 20) -> int:
        """Add two numbers asynchronously."""
        received.append((first, second))
        return first + second

    selected = async_add if execution == "native_async" else add
    pack = ToolPack([selected])
    if execution == "sync":
        result = pack.execute(*args, resource_name=selected.__name__, **kwargs)
    else:
        result = await pack.async_execute(
            *args, resource_name=selected.__name__, **kwargs
        )

    assert result == expected
    assert received == ([(10, 20)] if expected == 30 else [(1, 2)])


@pytest.mark.asyncio
@pytest.mark.parametrize("execution", ["sync", "native_async", "thread"])
async def test_tool_pack_forwards_required_positional_arguments(execution: str) -> None:
    @tool
    def multiply(first: int, second: int) -> int:
        """Multiply two numbers."""
        return first * second

    @tool
    async def async_multiply(first: int, second: int) -> int:
        """Multiply two numbers asynchronously."""
        return first * second

    selected = async_multiply if execution == "native_async" else multiply
    pack = ToolPack([selected])
    if execution == "sync":
        assert pack.execute(3, 7, resource_name=selected.__name__) == 21
    else:
        assert await pack.async_execute(3, 7, resource_name=selected.__name__) == 21


@pytest.mark.asyncio
@pytest.mark.parametrize("execution", ["sync", "native_async", "thread"])
async def test_tool_pack_preserves_lookup_and_argument_errors(execution: str) -> None:
    @tool
    def require(value: int) -> int:
        """Return the required value."""
        return value

    @tool
    async def async_require(value: int) -> int:
        """Return the required value asynchronously."""
        return value

    selected = async_require if execution == "native_async" else require
    pack = ToolPack([selected])
    with pytest.raises(ToolNotFoundException):
        if execution == "sync":
            pack.execute(resource_name="unknown")
        else:
            await pack.async_execute(resource_name="unknown")
    with pytest.raises(ToolExecutionException, match="required positional argument"):
        if execution == "sync":
            pack.execute(resource_name=selected.__name__)
        else:
            await pack.async_execute(resource_name=selected.__name__)
