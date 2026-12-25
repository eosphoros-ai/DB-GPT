"""Public tool construction preserves Pydantic schemas without a type keyword."""

import json
from typing import Any, Literal, Type

import pytest
from jsonschema import Draft202012Validator

from dbgpt._private.pydantic import BaseModel, Field
from dbgpt.agent.resource import FunctionTool, ToolPack


class RequiredPayload(BaseModel):
    payload: Any = Field(description="Arbitrary JSON data.")


class DefaultPayload(BaseModel):
    payload: Any = Field(None, description="Arbitrary JSON data.")


def echo(payload: Any) -> Any:
    """Return the supplied data."""
    return payload


def echo_default(payload: Any = None) -> Any:
    """Return the supplied data or None."""
    return payload


async def async_echo(payload: Any) -> Any:
    """Return the supplied data asynchronously."""
    return payload


async def async_echo_default(payload: Any = None) -> Any:
    """Return the supplied data or None asynchronously."""
    return payload


@pytest.mark.asyncio
@pytest.mark.parametrize("required", [True, False])
@pytest.mark.parametrize("native_async", [True, False])
async def test_function_tool_accepts_any_args_schema(
    required: bool, native_async: bool
) -> None:
    schema = RequiredPayload if required else DefaultPayload
    if native_async:
        function = async_echo if required else async_echo_default
    else:
        function = echo if required else echo_default
    explicit = FunctionTool("echo", function, args_schema=schema)
    inferred = FunctionTool("echo", function)
    pack = ToolPack([explicit])

    parameters = explicit.parameters_schema()
    assert (
        parameters["properties"]["payload"]
        == schema.model_json_schema()["properties"]["payload"]
    )
    assert explicit.args["payload"].type == inferred.args["payload"].type == "any"
    assert explicit.args["payload"].required is required
    validator = Draft202012Validator(parameters)
    assert validator.is_valid({}) is (not required)

    for value in (None, True, 3, 1.5, "text", [1, None], {"nested": [True, None]}):
        assert validator.is_valid({"payload": value})
        if native_async:
            assert await explicit.async_execute(payload=value) == value
        else:
            assert explicit.execute(payload=value) == value
        assert await pack.async_execute(resource_name="echo", payload=value) == value

    if required:
        with pytest.raises(TypeError, match="payload"):
            if native_async:
                await explicit.async_execute()
            else:
                explicit.execute()
    elif native_async:
        assert await explicit.async_execute() is None
    else:
        assert explicit.execute() is None


class MixedLiteralPayload(BaseModel):
    payload: Literal[1, "cached"]


@pytest.mark.asyncio
async def test_mixed_literal_choices_in_default_prompt() -> None:
    tool = FunctionTool("echo", echo, args_schema=MixedLiteralPayload)
    prompt, _ = await tool.get_prompt()
    (payload,) = json.loads(prompt.split("Parameters: ", 1)[1])
    assert json.loads(payload["type"]) == {"enum": [1, "cached"]}


class StringPayload(BaseModel):
    payload: str


class NestedPayload(BaseModel):
    payload: list[dict[str, Any]]


@pytest.mark.parametrize(
    "schema,accepted,rejected",
    [
        (MixedLiteralPayload, "cached", "other"),
        (StringPayload, "text", 42),
        (NestedPayload, [{"nested": [None, True]}], ["not an object"]),
    ],
)
def test_function_tool_keeps_args_schema_constraints(
    schema: Type[BaseModel], accepted: Any, rejected: Any
) -> None:
    explicit = FunctionTool("echo", echo, args_schema=schema)
    property_schema = explicit.parameters_schema()["properties"]["payload"]
    expected = schema.model_json_schema()["properties"]["payload"]
    assert property_schema == {**expected, "description": expected["title"]}
    validator = Draft202012Validator(explicit.parameters_schema())
    assert validator.is_valid({"payload": accepted})
    assert not validator.is_valid({"payload": rejected})
    assert not validator.is_valid({})
    assert explicit.execute(payload=accepted) == accepted
