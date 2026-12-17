from dataclasses import dataclass, field
from typing import Dict, List, Union

import pytest

from dbgpt._private.pydantic import ValidationError
from dbgpt.core.awel.operators.common_operator import MapOperator

from ..base import (
    IOField,
    Parameter,
    ResourceMetadata,
    ViewMetadata,
    auto_register_resource,
    register_resource,
)


def test_show_metadata():
    class MyMapOperator(MapOperator[int, int]):
        metadata = ViewMetadata(
            label="MyMapOperator",
            name="MyMapOperator",
            category="llm",
            description="MyMapOperator",
            parameters=[],
            inputs=[
                IOField.build_from(
                    "Input", "input", int, description="The input of the map function."
                )
            ],
            outputs=[
                IOField.build_from("Output", "output", int, description="The output.")
            ],
        )

    metadata = MyMapOperator.metadata
    dict_data = metadata.to_dict()
    view_data = ViewMetadata(**dict_data)
    new_task = MyMapOperator.build_from(view_data)
    assert new_task.metadata == metadata


@pytest.mark.asyncio
async def test_create_with_params():
    class MyPowOperator(MapOperator[int, int]):
        metadata = ViewMetadata(
            label="Pow Operator",
            name="my_pow_operator",
            category="common",
            description="Calculate the power of the input.",
            parameters=[
                Parameter.build_from(
                    "Exponent",
                    "exponent",
                    int,
                    default=2,
                    description="The exponent of the pow.",
                ),
            ],
            inputs=[
                IOField.build_from(
                    "Input Number",
                    "input_number",
                    int,
                    description="The number to calculate the power.",
                ),
            ],
            outputs=[
                IOField.build_from(
                    "Output", "output", int, description="The output of the pow."
                ),
            ],
        )

        def __init__(self, exponent: int, **kwargs):
            super().__init__(**kwargs)
            self._exp = exponent

        async def map(self, input_number: int) -> int:
            return pow(input_number, self._exp)

    metadata = MyPowOperator.metadata
    dict_data = metadata.to_dict()
    dict_data["parameters"][0]["value"] = 3
    view_metadata = ViewMetadata(**dict_data)
    new_task = MyPowOperator.build_from(view_metadata)
    assert new_task is not None
    assert new_task._exp == 3
    assert await new_task.call(2) == 8


@pytest.mark.asyncio
async def test_create_with_resource():
    class LLMClient:
        pass

    @register_resource(
        label="MyLLMClient",
        name="my_llm_client",
        category="llm_client",
        description="Client for LLM.",
        parameters=[
            Parameter.build_from(label="The API Key", name="api_key", type=str)
        ],
    )
    class MyLLMClient(LLMClient):
        def __init__(self, api_key: str):
            self._api_key = api_key

    class MyLLMOperator(MapOperator[str, str]):
        metadata = ViewMetadata(
            label="MyLLMOperator",
            name="my_llm_operator",
            category="llm",
            description="MyLLMOperator",
            parameters=[
                Parameter.build_from(
                    "LLM Client",
                    "llm_client",
                    LLMClient,
                    description="The LLM Client.",
                ),
            ],
            inputs=[
                IOField.build_from(
                    "Input",
                    "input_value",
                    str,
                    description="The input of the map function.",
                )
            ],
            outputs=[
                IOField.build_from("Output", "output", str, description="The output.")
            ],
        )

        def __init__(self, llm_client: LLMClient, **kwargs):
            super().__init__(**kwargs)
            self._llm_client = llm_client

        async def map(self, input_value: str) -> str:
            return f"User: {input_value}\nAI: Hello"

    metadata_name = f"_resource_metadata_{MyLLMClient.__name__}"
    resource_metadata: ResourceMetadata = getattr(MyLLMClient, metadata_name)
    resource_metadata_dict = resource_metadata.to_dict()
    resource_metadata_dict["parameters"][0]["value"] = "dummy_api_key"
    resource_data_id = "uuid_resource_123"
    new_resource_metadata = ResourceMetadata(**resource_metadata_dict)
    resource_data = {resource_data_id: new_resource_metadata}

    metadata = MyLLMOperator.metadata
    dict_data = metadata.to_dict()
    dict_data["parameters"][0]["value"] = resource_data_id
    view_metadata = ViewMetadata(**dict_data)

    new_task = MyLLMOperator.build_from(view_metadata, resource_data)
    assert new_task is not None
    assert await new_task.call("hello") == "User: hello\nAI: Hello"


def test_auto_register_scalar_union_parameter_is_common():
    @auto_register_resource(label="Scalar Union Resource", name="scalar_union_resource")
    @dataclass
    class ScalarUnionResource:
        count: Union[int, str] = 1
        title: str = "hello"

    metadata_name = f"_resource_metadata_{ScalarUnionResource.__name__}"
    resource_metadata: ResourceMetadata = getattr(ScalarUnionResource, metadata_name)
    parameters = {param.name: param for param in resource_metadata.parameters}
    assert parameters["count"].category == "common"
    assert parameters["count"].type_name == "integer, string"
    assert parameters["count"].type_cls == "builtins.int,builtins.str"
    assert parameters["title"].category == "common"

    # Round-tripping through the UI dict keeps it a common parameter,
    # and a value typed into the UI is converted to a member type.
    restored = Parameter.build_from_ui(parameters["count"].to_dict())
    assert restored.category == "common"
    assert restored.type_cls == "builtins.int,builtins.str"
    restored.value = "2"
    assert restored.get_typed_value() == 2
    restored.value = "two"
    assert restored.get_typed_value() == "two"


def _int_float_union_parameter(**kwargs):
    values = {
        "label": "Amount",
        "name": "amount",
        "type_name": "integer, number",
        "type_cls": "builtins.int,builtins.float",
        "category": "common",
        "optional": True,
        "default": 1,
    }
    values.update(kwargs)
    return Parameter(**values)


def test_union_parameter_rejects_value_matching_no_member():
    # A value no member can convert is rejected, the same way a plain
    # int parameter rejects it, instead of passing through as a string.
    with pytest.raises(ValidationError):
        _int_float_union_parameter(value="abc")

    parameter = _int_float_union_parameter()
    parameter.value = "abc"
    with pytest.raises(ValueError):
        parameter.get_typed_value()

    # Values a later member accepts still convert to that member.
    parameter.value = "1.5"
    assert parameter.get_typed_value() == 1.5
    parameter.value = "2"
    assert parameter.get_typed_value() == 2
    assert isinstance(parameter.get_typed_value(), int)


def test_union_parameter_keeps_variable_placeholder():
    # pre_fill converts value and default during construction, before
    # get_typed_value checks for placeholders, so both must survive.
    placeholder = "${dbgpt.core.flow.params:amount@global}"
    parameter = _int_float_union_parameter(value=placeholder, default=placeholder)
    assert parameter.value == placeholder
    assert parameter.default == placeholder
    assert parameter.get_typed_default() == placeholder
    assert type(parameter.get_typed_value()).__name__ == "VariablesPlaceHolder"


def test_optional_numeric_union_treats_empty_string_as_unset():
    # Clearing the UI input stores an empty string instead of the null
    # InputNumber used to emit. It must count as unset so the default
    # fallback in to_runnable_parameter can run.
    parameter = _int_float_union_parameter(value="")
    assert parameter.value is None
    assert parameter.get_typed_value() is None
    assert parameter.to_runnable_parameter(parameter.get_typed_value()) == {
        "amount": 1
    }

    # The same holds when the empty string is assigned after construction,
    # as happens with a saved flow.
    parameter.value = ""
    assert parameter.get_typed_value() is None

    # A union with a string member keeps the empty string as a real value.
    text_parameter = Parameter(
        label="Count",
        name="count",
        type_name="integer, string",
        type_cls="builtins.int,builtins.str",
        category="common",
        optional=True,
        default=1,
        value="",
    )
    assert text_parameter.value == ""
    assert text_parameter.get_typed_value() == ""

    # A required numeric union still rejects the empty string.
    required = _int_float_union_parameter(optional=False, default=None, value="")
    with pytest.raises(ValueError):
        required.get_typed_value()


def test_auto_register_list_and_dict_union_parameters_are_common():
    @auto_register_resource(label="Mode Resource", name="mode_union_resource")
    @dataclass
    class ModeResource:
        mode: Union[List[int], str] = "auto"
        cfg: Union[str, Dict[str, int]] = "auto"
        ratio: Union[int, List[int]] = 1
        choice: Union[str, int] = field(
            default="auto", metadata={"valid_values": ["auto", 1]}
        )

    metadata_name = f"_resource_metadata_{ModeResource.__name__}"
    resource_metadata: ResourceMetadata = getattr(ModeResource, metadata_name)
    parameters = {param.name: param for param in resource_metadata.parameters}

    assert parameters["mode"].category == "common"
    assert parameters["mode"].type_name == "array, string"
    assert parameters["mode"].type_cls == "builtins.list,builtins.str"
    assert parameters["cfg"].category == "common"
    assert parameters["cfg"].type_name == "string, object"
    assert parameters["cfg"].type_cls == "builtins.str,builtins.dict"
    assert parameters["ratio"].category == "common"
    assert parameters["ratio"].type_name == "integer, array"
    assert parameters["ratio"].type_cls == "builtins.int,builtins.list"

    # With other resources configured, the literal value passes through
    # unchanged instead of being read as a resource id.
    resources = {"other": resource_metadata}
    instances = {"other": object()}
    assert parameters["mode"].to_runnable_parameter(
        "auto", resources=resources, key_to_resource_instance=instances
    ) == {"mode": "auto"}
    assert parameters["cfg"].to_runnable_parameter(
        "auto", resources=resources, key_to_resource_instance=instances
    ) == {"cfg": "auto"}

    # Round-tripping through the UI dict keeps them common parameters,
    # and each member type still accepts its own values.
    restored = Parameter.build_from_ui(parameters["mode"].to_dict())
    assert restored.category == "common"
    assert restored.type_cls == "builtins.list,builtins.str"
    restored.value = [1, 2]
    assert restored.get_typed_value() == [1, 2]
    restored.value = "auto"
    assert restored.get_typed_value() == "auto"

    parameters["cfg"].value = {"a": 1}
    assert parameters["cfg"].get_typed_value() == {"a": 1}

    # A string that is neither an int nor a list matches no member.
    parameters["ratio"].value = "abc"
    with pytest.raises(ValueError):
        parameters["ratio"].get_typed_value()

    # The option list survives, so the UI can render a select for it.
    assert parameters["choice"].category == "common"
    assert [
        (option.label, option.value) for option in parameters["choice"].options
    ] == [("auto", "auto"), ("1", 1)]
