import pytest

from dbgpt.component import SystemApp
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


def test_service_is_conversation_owner(system_app: SystemApp, config: BaseServeConfig):
    conv_storage = InMemoryStorage()
    message_storage = InMemoryStorage()
    instance = Service(
        system_app,
        config,
        storage=conv_storage,
        message_storage=message_storage,
    )
    instance.init_app(system_app)
    conv = instance.create_storage_conv(
        ServeRequest(
            conv_uid="conv-owner",
            chat_mode="chat_normal",
            user_name="alice",
            sys_code="tenant-a",
        ),
        load_message=False,
    )
    conv.save_to_storage()

    assert instance.is_conversation_owner("conv-owner", "alice", "tenant-a")
    assert not instance.is_conversation_owner("conv-owner", "bob", "tenant-a")
    assert not instance.is_conversation_owner("conv-owner", "alice", "tenant-b")
    assert not instance.is_conversation_owner("missing-conversation", "alice")


# Add more test cases according to your own logic
