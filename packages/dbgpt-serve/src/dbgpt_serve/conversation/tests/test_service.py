import sys
from types import ModuleType

import pytest

from dbgpt.component import SystemApp
from dbgpt.core import StorageConversation
from dbgpt.core.interface.message import ConversationIdentifier
from dbgpt.core.interface.storage import InMemoryStorage
from dbgpt.storage.metadata import db
from dbgpt_serve.core import BaseServeConfig
from dbgpt_serve.core.tests.conftest import (  # noqa: F401
    asystem_app,
    client,
    config,
    system_app,
)

from ..api.schemas import ServeRequest
from ..service.service import Service


@pytest.fixture(autouse=True)
def setup_and_teardown():
    db.init_db("sqlite:///:memory:")
    db.create_all()
    yield


@pytest.fixture
def service(system_app: SystemApp, config: BaseServeConfig):
    instance = Service(system_app, config)
    instance.init_app(system_app)
    return instance


@pytest.fixture
def default_entity_dict():
    # TODO: build your default entity dict
    return {}


@pytest.mark.parametrize(
    "system_app",
    [{"app_config": {"DEBUG": True, "dbgpt.serve.test_key": "hello"}}],
    indirect=True,
)
def test_config_exists(service: Service):
    system_app = service._system_app
    assert system_app.config.get("DEBUG") is True
    assert system_app.config.get("dbgpt.serve.test_key") == "hello"
    assert service.config is not None


def test_service_create(service: Service, default_entity_dict):
    # TODO: implement your test case
    # eg. entity: ServerResponse = service.create(ServeRequest(**default_entity_dict))
    # ...
    pass


def test_service_update(service: Service, default_entity_dict):
    # TODO: implement your test case
    pass


def test_service_get(service: Service, default_entity_dict):
    # TODO: implement your test case
    pass


def test_service_delete(service: Service, default_entity_dict):
    # TODO: implement your test case
    pass


def test_service_get_list(service: Service):
    # TODO: implement your test case
    pass


def test_service_get_list_by_page(service: Service):
    # TODO: implement your test case
    pass


# Add more test cases according to your own logic


@pytest.mark.parametrize("method_name", ["delete", "clear"])
def test_service_delete_and_clear_require_owner(
    system_app: SystemApp, config: BaseServeConfig, method_name: str, monkeypatch
):
    class _AgentCleanupDao:
        def delete_chat_message(self, conv_id: str):
            return True

    agent_db = ModuleType("dbgpt_serve.agent.db")
    agent_db.GptsConversationsDao = _AgentCleanupDao
    agent_db.GptsMessagesDao = _AgentCleanupDao
    monkeypatch.setitem(sys.modules, "dbgpt_serve.agent.db", agent_db)
    conv_storage = InMemoryStorage()
    service = Service(
        system_app,
        config,
        storage=conv_storage,
        message_storage=InMemoryStorage(),
    )
    service.init_app(system_app)
    service.create_storage_conv(
        ServeRequest(
            conv_uid="conv-owner",
            chat_mode="chat_normal",
            user_name="alice",
            sys_code="tenant-a",
        ),
        load_message=False,
    ).save_to_storage()

    method = getattr(service, method_name)
    assert not method(
        ServeRequest(conv_uid="conv-owner", user_name="bob", sys_code="tenant-a")
    )
    assert not method(
        ServeRequest(conv_uid="conv-owner", user_name="alice", sys_code="tenant-b")
    )
    assert (
        conv_storage.load(ConversationIdentifier("conv-owner"), StorageConversation)
        is not None
    )

    assert method(
        ServeRequest(conv_uid="conv-owner", user_name="alice", sys_code="tenant-a")
    )
    assert (
        conv_storage.load(ConversationIdentifier("conv-owner"), StorageConversation)
        is None
    )
