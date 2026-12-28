"""Tests for model request message validation."""

import pytest

from dbgpt.core.interface.llm import ModelRequest
from dbgpt.core.interface.message import ModelMessage, ModelMessageRoleType


def test_get_single_user_message():
    message = ModelMessage.build_human_message("Hello")
    request = ModelRequest(model="test", messages=[message])

    assert request.get_single_user_message() == message


@pytest.mark.parametrize(
    "roles",
    [
        [],
        [ModelMessageRoleType.AI],
        [ModelMessageRoleType.SYSTEM],
        [ModelMessageRoleType.HUMAN, ModelMessageRoleType.AI],
        [ModelMessageRoleType.SYSTEM, ModelMessageRoleType.HUMAN],
    ],
)
def test_get_single_user_message_rejects_invalid_messages(roles):
    messages = [ModelMessage(role=role, content="Hello") for role in roles]
    request = ModelRequest(model="test", messages=messages)

    with pytest.raises(ValueError):
        request.get_single_user_message()
